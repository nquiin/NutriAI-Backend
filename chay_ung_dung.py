# file: backend/chay_ung_dung.py

# --- Imports ---
from flask import Flask, jsonify, request
from flask_cors import CORS
import firebase_admin
from firebase_admin import credentials, firestore
from openai import OpenAI
from werkzeug.security import generate_password_hash, check_password_hash
import traceback
from datetime import datetime, timedelta
from flask_jwt_extended import create_access_token, jwt_required, get_jwt_identity, JWTManager

# --- Import từ các module đã tách ---
from cau_hinh import CauHinh
from ai_goi_y import suggest_foods_by_ml, call_openai_for_chat
from tien_ich_db import (
    get_user_profile_from_firebase, 
    save_chat_session_to_firebase, 
    search_foods_in_postgres,
    log_meal_to_firebase,
    get_meal_history_from_firebase
)

# ------------------------------
# KHỞI TẠO ỨNG DỤNG VÀ CÁC DỊCH VỤ
# ------------------------------
app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False 
CORS(app)

# Cấu hình JWT (JSON Web Token) để xác thực người dùng
app.config["JWT_SECRET_KEY"] = "mot-chuoi-bi-mat-rat-dai-va-an-toan-nen-thay-doi-sau" 
jwt = JWTManager(app)

# Khởi tạo Firebase Admin
try:
    cred = credentials.Certificate(CauHinh.FIREBASE_CREDENTIALS)
    firebase_admin.initialize_app(cred)
    db_firestore = firestore.client()
    print("✅ Kết nối Firebase thành công!")
except Exception as e:
    print(f"❌ Lỗi nghiêm trọng khi kết nối Firebase: {e}")
    db_firestore = None

# Khởi tạo OpenAI Client
try:
    if not CauHinh.OPENAI_API_KEY:
        raise ValueError("OPENAI_API_KEY chưa được thiết lập trong file .env")
    openai_client = OpenAI(api_key=CauHinh.OPENAI_API_KEY)
    print("✅ Khởi tạo OpenAI Client thành công!")
except Exception as e:
    print(f"❌ Lỗi nghiêm trọng khi khởi tạo OpenAI Client: {e}")
    openai_client = None

# ------------------------------
# HÀM TIỆN ÍCH
# ------------------------------
def calculate_tdee(gender, weight, height, age, activity_level, goal):
    """Tính toán lượng calo cần thiết hàng ngày (TDEE)"""
    if gender == 'male':
        bmr = 10 * weight + 6.25 * height - 5 * age + 5
    else: # female
        bmr = 10 * weight + 6.25 * height - 5 * age - 161
    activity_multipliers = {
        'sedentary': 1.2, 'lightly_active': 1.375, 'moderately_active': 1.55,
        'very_active': 1.725, 'extra_active': 1.9,
    }
    tdee = bmr * activity_multipliers.get(activity_level, 1.2)
    if goal == 'lose_weight': return tdee - 500
    elif goal == 'gain_weight': return tdee + 500
    else: return tdee

# ------------------------------
# API ENDPOINTS
# ------------------------------
@app.route('/')
def home():
    return jsonify({"message": "Chào mừng đến với API của Ứng dụng Dinh dưỡng!"})

# --- API Xác thực ---
@app.route('/api/register', methods=['POST'])
def register_endpoint():
    try:
        data = request.get_json()
        email = data['email']
        users_ref = db_firestore.collection('users')
        if users_ref.where('email', '==', email).get():
             return jsonify({"error": "Email đã tồn tại."}), 409

        hashed_password = generate_password_hash(data['password'])
        user_data = {
            'name': data['name'], 'email': email, 'password_hash': hashed_password,
            'age': None, 'gender': 'male', 'height': None, 'weight': None,
            'activity_level': 'sedentary', 'goal': 'maintain_weight', 'diet_type': 'any',
            'created_at': firestore.SERVER_TIMESTAMP
        }
        users_ref.add(user_data)
        return jsonify({"message": "Đăng ký thành công!"}), 201
    except Exception as e:
        print(f"❌ Lỗi tại /api/register: {e}"); traceback.print_exc()
        return jsonify({"error": "Lỗi server khi đăng ký."}), 500

@app.route('/api/login', methods=['POST'])
def login_endpoint():
    try:
        data = request.get_json()
        email = data['email']; password = data['password']
        users_ref = db_firestore.collection('users')
        query_result = users_ref.where('email', '==', email).limit(1).get()
        if not query_result:
            return jsonify({"error": "Email hoặc mật khẩu không chính xác."}), 401
        user_doc = query_result[0]
        user_data = user_doc.to_dict()
        if not check_password_hash(user_data.get('password_hash', ''), password):
            return jsonify({"error": "Email hoặc mật khẩu không chính xác."}), 401
        access_token = create_access_token(identity=user_doc.id)
        return jsonify({"access_token": access_token})
    except Exception as e:
        print(f"❌ Lỗi tại /api/login: {e}"); traceback.print_exc()
        return jsonify({"error": "Lỗi server khi đăng nhập."}), 500

# --- API Người dùng (Profile) ---
@app.route('/api/profile', methods=['GET', 'PUT'])
@jwt_required()
def profile_endpoint():
    current_user_id = get_jwt_identity()
    user_ref = db_firestore.collection('users').document(current_user_id)
    if request.method == 'GET':
        user_doc = user_ref.get()
        if not user_doc.exists: return jsonify({"error": "Không tìm thấy người dùng."}), 404
        user_data = user_doc.to_dict(); user_data.pop('password_hash', None)
        return jsonify(user_data)
    if request.method == 'PUT':
        data_to_update = request.get_json(); data_to_update.pop('email', None)
        user_ref.update(data_to_update)
        return jsonify({"message": "Cập nhật thông tin thành công!"})

# --- API Gợi ý Thực đơn ---
@app.route('/api/suggest_ml', methods=['POST'])
@jwt_required()
def suggest_ml_endpoint():
    try:
        current_user_id = get_jwt_identity()
        user_profile = get_user_profile_from_firebase(db_firestore, current_user_id) or {}
        request_data = request.get_json() or {}
        exclude_ids = request_data.get('exclude_ids', [])
        
        gender = user_profile.get('gender') or 'male'
        weight = user_profile.get('weight') or 65
        height = user_profile.get('height') or 170
        age = user_profile.get('age') or 25
        activity_level = user_profile.get('activity_level') or 'sedentary'
        goal = user_profile.get('goal') or 'maintain_weight'
        diet_type = user_profile.get('diet_type') or 'any'
        
        is_profile_complete = all(v is not None for v in [user_profile.get('age'), user_profile.get('height'), user_profile.get('weight')])
        daily_calories = calculate_tdee(gender, weight, height, age, activity_level, goal)
        calories_per_meal = daily_calories / 3

        suggestions = suggest_foods_by_ml(diet_type, goal, calories_per_meal, 3, exclude_ids)
        
        return jsonify({
            "suggestions": suggestions,
            "calculated_daily_calories": daily_calories,
            "is_profile_complete": is_profile_complete
        })
    except Exception as e:
        print(f"❌ Lỗi crash tại /api/suggest_ml: {e}"); traceback.print_exc()
        return jsonify({"error": "Lỗi server khi tạo thực đơn."}), 500

# --- API THAY THẾ MÓN ĂN (Hoàn thiện) ---
@app.route('/api/suggest_one_meal', methods=['POST'])
@jwt_required()
def suggest_one_meal_endpoint():
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        meal_to_replace = data.get('meal_to_replace', {})
        exclude_ids = data.get('exclude_ids', [])

        user_profile = get_user_profile_from_firebase(db_firestore, current_user_id) or {}
        
        # Thêm cả ID của món cần thay thế vào danh sách loại trừ
        if meal_to_replace.get('id') and meal_to_replace.get('id') not in exclude_ids:
            exclude_ids.append(meal_to_replace.get('id'))

        suggestions = suggest_foods_by_ml(
            user_profile.get('diet_type', 'any'),
            user_profile.get('goal', 'maintain_weight'),
            meal_to_replace.get('calories', 500),
            num_suggestions=5, # Gợi ý 4 món để người dùng chọn
            exclude_ids=exclude_ids
        )
        if not suggestions:
            return jsonify({"error": "Không tìm được món ăn thay thế phù hợp."}), 404
        return jsonify({"suggestions": suggestions or[]})
    except Exception as e:
        print(f"❌ Lỗi crash tại /api/suggest_one_meal: {e}"); traceback.print_exc()
        return jsonify({"error": "Lỗi server khi đổi món."}), 500

# --- API Tìm kiếm Món ăn ---
@app.route('/api/search/foods', methods=['GET'])
@jwt_required()
def search_foods_endpoint():
    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify({"error": "Từ khóa tìm kiếm phải có ít nhất 2 ký tự."}), 400
    search_results = search_foods_in_postgres(query)
    if search_results is None:
        return jsonify({"error": "Lỗi server khi tìm kiếm."}), 500
    return jsonify(search_results)

# --- API Lịch sử Bữa ăn ---
@app.route('/api/log/meal', methods=['POST'])
@jwt_required()
def log_meal_endpoint():
    current_user_id = get_jwt_identity()
    food_data = request.get_json()
    if not food_data: return jsonify({"error": "Không có dữ liệu món ăn."}), 400
    success = log_meal_to_firebase(db_firestore, current_user_id, food_data)
    if success: return jsonify({"message": "Đã lưu bữa ăn thành công!"}), 201
    else: return jsonify({"error": "Lỗi server khi lưu bữa ăn."}), 500

@app.route('/api/log/history', methods=['GET'])
@jwt_required()
def get_history_endpoint():
    current_user_id = get_jwt_identity()
    time_range = request.args.get('range', 'day') 
    history = get_meal_history_from_firebase(db_firestore, current_user_id, time_range)
    if history is not None: return jsonify(history)
    else: return jsonify({"error": "Lỗi server khi lấy lịch sử."}), 500

# --- API Chatbot ---
@app.route('/api/chat', methods=['POST'])
@jwt_required()
def chat_endpoint():
    try:
        current_user_id = get_jwt_identity()
        data = request.get_json()
        
        # Mong đợi nhận "messages" (mảng) và "conversation_id" (chuỗi)
        messages = data.get("messages")
        conversation_id = data.get("conversation_id")
        
        if not messages or not isinstance(messages, list): 
            return jsonify({"error": "Vui lòng cung cấp mảng tin nhắn."}), 400
        if not conversation_id:
            return jsonify({"error": "Vui lòng cung cấp ID cuộc hội thoại."}), 400

        user_profile = get_user_profile_from_firebase(db_firestore, current_user_id) or {}
        
        last_user_message = messages[-1]['content'] if messages and messages[-1]['role'] == 'user' else ""

        ai_reply = call_openai_for_chat(
            openai_client, 
            current_user_id, 
            messages, # Truyền toàn bộ mảng vào
            user_profile.get("diet_type", "any"), 
            user_profile.get("goal", "healthy"), 
            []
        )
        
        # Lưu lại tin nhắn vào đúng cuộc hội thoại
        save_chat_session_to_firebase(
            db_firestore, 
            current_user_id, 
            conversation_id,
            last_user_message, 
            ai_reply
        )
        
        return jsonify({"response": ai_reply})
    except Exception as e:
        print(f"❌ Lỗi tại /api/chat: {e}"); traceback.print_exc()
        return jsonify({"error": "Lỗi server khi chat."}), 500


# ------------------------------
# CHẠY ỨNG DỤNG
# ------------------------------
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)