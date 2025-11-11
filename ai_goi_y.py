# file: backend/ai_goi_y.py
import joblib
import numpy as np
from openai import OpenAI

# Tải gói dữ liệu đã được đóng gói từ file huấn luyện
try:
    model_data = joblib.load('food_model.pkl')
    
    # Giải nén các thành phần từ dictionary
    model = model_data['model']
    scaler = model_data['scaler']
    df = model_data['df']
    features = model_data['features']
    
    print("✅ Mô hình Machine Learning và dữ liệu đã được tải thành công!")
except FileNotFoundError:
    print("\n❌ LỖI: Không tìm thấy file 'food_model.pkl'.")
    print("👉 Vui lòng chạy file 'huan_luyen_model.py' để tạo model trước khi chạy ứng dụng.\n")
    model, scaler, df, features = None, None, None, None
except Exception as e:
    print(f"❌ Lỗi không xác định khi tải mô hình ML: {e}")
    model, scaler, df, features = None, None, None, None

def suggest_foods_by_ml(diet_type='any', goal='healthy', max_calories_per_meal=700, num_suggestions=5):
    """
    Gợi ý món ăn bằng mô hình KNN đã huấn luyện.
    Hàm này tạo một 'món ăn lý tưởng' dựa trên yêu cầu, chuẩn hóa nó,
    và tìm các món ăn thật gần nhất trong không gian đặc trưng.
    """
    if model is None:
        print("Lỗi: Model chưa được tải, không thể đưa ra gợi ý.")
        return []

    # 1. TẠO VECTOR MÓN ĂN LÝ TƯỞNG (QUERY VECTOR)
    # Đây là một vector đại diện cho món ăn hoàn hảo mà người dùng đang tìm kiếm.
    ideal_food = {
        'calories': 500, 'protein': 25, 'fat': 15, 'carbs': 50,
        # Chuyển đổi 'vegetarian' thành số (1 cho chay, 0 cho không)
        'is_vegetarian': 1 if diet_type == 'vegetarian' else 0
    }

    # Điều chỉnh vector lý tưởng dựa trên mục tiêu
    if goal == 'lose_weight': # Giảm cân
        ideal_food['calories'] = 350
        ideal_food['carbs'] = 30
        ideal_food['fat'] = 10
    elif goal == 'gain_muscle': # Tăng cơ
        ideal_food['calories'] = 600
        ideal_food['protein'] = 35

    # Chuyển dictionary thành mảng numpy theo ĐÚNG THỨ TỰ của `features` đã huấn luyện
    query = np.array([ideal_food[feature] for feature in features]).reshape(1, -1)

    # 2. CHUẨN HÓA VECTOR TRUY VẤN
    # Phải sử dụng CÙNG MỘT scaler đã dùng để huấn luyện mô hình
    query_scaled = scaler.transform(query)

    # 3. TÌM KIẾM CÁC MÓN ĂN GẦN NHẤT
    # Model sẽ trả về khoảng cách và chỉ số (index) của các hàng xóm gần nhất
    distances, indices = model.kneighbors(query_scaled)
    
    # Lấy ra thông tin của các món ăn được gợi ý từ dataframe gốc
    suggested_df = df.iloc[indices[0]]

    # 4. LỌC KẾT QUẢ CUỐI CÙNG DỰA TRÊN CÁC RÀNG BUỘC
    final_suggestions = suggested_df[suggested_df['calories'] <= max_calories_per_meal]
    
    # Nếu người dùng yêu cầu đồ chay, chỉ lấy các món chay
    if diet_type == 'vegetarian':
        final_suggestions = final_suggestions[final_suggestions['is_vegetarian'] == True]

    # Trả về kết quả dưới dạng danh sách các dictionary
    return final_suggestions.head(num_suggestions).to_dict(orient='records')

def call_openai_for_chat(openai_client: OpenAI, user_id: str, message: str, diet_type: str, goal: str, foods_context: list):
    """Gọi API của OpenAI để thực hiện chức năng chatbot."""
    if not openai_client:
        return "Xin lỗi, chức năng chat hiện không khả dụng."
        
    try:
        # Tạo ngữ cảnh từ danh sách món ăn
        foods_str = ", ".join([f['name'] for f in foods_context[:5]]) if foods_context else "không có"
        
        system_prompt = f"""
        Bạn là NutriAI, một trợ lý dinh dưỡng ảo chuyên nghiệp và thân thiện, luôn trả lời bằng tiếng Việt.
        Hãy phân tích yêu cầu của người dùng một cách ngắn gọn và hữu ích dựa trên thông tin sau:
        - ID người dùng: '{user_id}'
        - Mục tiêu của họ: '{goal}' (ví dụ: 'lose_weight' là giảm cân, 'gain_muscle' là tăng cơ, 'healthy' là ăn uống lành mạnh)
        - Chế độ ăn của họ: '{diet_type}' (ví dụ: 'vegetarian' là ăn chay, 'any' là bất kỳ)
        - Một vài món ăn tham khảo trong hệ thống của chúng ta: {foods_str}.
        Hãy đưa ra lời khuyên, giải thích hoặc gợi ý phù hợp.
        """
        
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini", # Sử dụng model mới và tiết kiệm chi phí
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": message}
            ],
            max_tokens=300, # Giới hạn độ dài câu trả lời
            temperature=0.5 # Giảm tính ngẫu nhiên để câu trả lời nhất quán hơn
        )
        return response.choices[0].message.content.strip()
        
    except Exception as e:
        print(f"❌ Lỗi khi gọi OpenAI API: {e}")
        return "Xin lỗi, tôi đang gặp một sự cố nhỏ. Bạn vui lòng thử lại sau nhé."