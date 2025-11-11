# file: backend/chay_ung_dung.py
from flask import Flask, jsonify, request
from flask_cors import CORS
import firebase_admin
from firebase_admin import credentials, firestore
from openai import OpenAI
import traceback # <<< CẢI TIẾN >>>: Import thư viện để in lỗi chi tiết hơn

# Import từ các module đã tách
from cau_hinh import CauHinh
from ai_goi_y import suggest_foods_by_ml, call_openai_for_chat
from tien_ich_db import get_user_profile_from_firebase, save_chat_session_to_firebase, get_foods_from_postgres

# ------------------------------
# KHỞI TẠO ỨNG DỤNG VÀ CÁC DỊCH VỤ
# ------------------------------
app = Flask(__name__)
app.config['JSON_AS_ASCII'] = False 
CORS(app)

# Khởi tạo Firebase Admin
try:
    # <<< CẢI TIẾN >>>: Kiểm tra xem file credentials có tồn tại không
    if not CauHinh.FIREBASE_CREDENTIALS:
        raise FileNotFoundError("Đường dẫn tới file Firebase credentials chưa được thiết lập trong .env")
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
# API ENDPOINTS
# ------------------------------

@app.route('/')
def home():
    return jsonify({"message": "Chào mừng đến với API của Ứng dụng Dinh dưỡng!"})

@app.route('/api/foods', methods=['GET'])
def get_foods_endpoint():
    """Endpoint để lấy danh sách món ăn từ PostgreSQL."""
    foods = get_foods_from_postgres(limit=50) # Lấy 50 món ngẫu nhiên
    if foods is not None:
        return jsonify(foods)
    return jsonify({"error": "Không thể lấy dữ liệu món ăn từ server"}), 500

@app.route('/api/suggest_ml', methods=['POST'])
def suggest_ml_endpoint():
    """Endpoint gợi ý món ăn bằng Machine Learning."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Request body không chứa dữ liệu JSON."}), 400
            
        user_id = data.get('user_id')

        user_profile = {}
        if user_id and db_firestore:
            user_profile = get_user_profile_from_firebase(db_firestore, user_id) or {}
        
        # <<< CẢI TIẾN >>>: Lấy thông tin một cách an toàn và có giá trị mặc định
        goal = user_profile.get('goal', data.get('goal', 'healthy'))
        diet_type = user_profile.get('diet_type', data.get('diet_type', 'any'))
        daily_calories = user_profile.get('daily_calories', data.get('daily_calories', 2000))
        
        # <<< CHÚ THÍCH >>>: Tạm thời chia calo cả ngày cho 3 bữa chính
        calories_per_meal = daily_calories / 3

        print(f"Gợi ý cho user: '{user_id}' với mục tiêu: '{goal}', chế độ ăn: '{diet_type}', calo/bữa: ~{int(calories_per_meal)}")

        suggestions = suggest_foods_by_ml(diet_type, goal, calories_per_meal, num_suggestions=5)
        
        if not suggestions:
             return jsonify({"message": "Không tìm thấy gợi ý nào phù hợp với tiêu chí của bạn."}), 404

        return jsonify({"suggestions": suggestions})
    except Exception as e:
        # <<< CẢI TIẾN >>>: In lỗi chi tiết ra console để debug, nhưng trả về thông báo chung cho client
        print(f"❌ Lỗi nghiêm trọng tại /api/suggest_ml: {e}")
        traceback.print_exc() # In chi tiết nguồn gốc lỗi
        return jsonify({"error": "Đã có lỗi xảy ra ở phía server."}), 500

@app.route('/api/chat', methods=['POST'])
def chat_endpoint():
    """Endpoint cho chatbot dinh dưỡng."""
    try:
        data = request.get_json()
        if not data:
            return jsonify({"error": "Request body không chứa dữ liệu JSON."}), 400

        user_id = data.get("user_id")
        message = data.get("message")

        # <<< CẢI TIẾN >>>: Kiểm tra đầu vào rõ ràng hơn
        if not user_id or not message:
            return jsonify({"error": "Vui lòng cung cấp cả 'user_id' và 'message'."}), 400
        if not db_firestore or not openai_client:
            return jsonify({"error": "Dịch vụ chưa sẵn sàng, vui lòng thử lại sau."}), 503

        # Lấy thông tin người dùng để cá nhân hóa câu trả lời
        user_profile = get_user_profile_from_firebase(db_firestore, user_id) or {}
        diet_type = user_profile.get("diet_type", "any")
        goal = user_profile.get("goal", "healthy")

        # Lấy một vài món ăn từ DB làm ngữ cảnh cho AI
        foods_context = get_foods_from_postgres(diet_type=diet_type, limit=10)

        # Gọi OpenAI để xử lý
        ai_reply = call_openai_for_chat(openai_client, user_id, message, diet_type, goal, foods_context)

        # Lưu lịch sử chat
        save_chat_session_to_firebase(db_firestore, user_id, message, ai_reply)

        return jsonify({"response": ai_reply})
    except Exception as e:
        print(f"❌ Lỗi nghiêm trọng tại /api/chat: {e}")
        traceback.print_exc()
        return jsonify({"error": "Đã có lỗi xảy ra ở phía server."}), 500

# ------------------------------
# CHẠY ỨNG DỤNG
# ------------------------------
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)