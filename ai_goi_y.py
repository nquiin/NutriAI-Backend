# file: backend/ai_goi_y.py
import joblib
import numpy as np
import pandas as pd
import traceback
from cau_hinh import CauHinh
from openai import OpenAI

# ------------------------------
# TẢI MODEL MACHINE LEARNING
# ------------------------------
try:
    model_data = joblib.load('food_model.pkl')
    model = model_data['model']
    scaler = model_data['scaler']
    df = model_data['df']
    features = model_data['features']
    print("✅ Mô hình Machine Learning và dữ liệu đã được tải thành công!")
except Exception as e:
    print(f"❌ Lỗi khi tải mô hình ML: {e}")

    model, scaler, df, features = None, None, None, None

# ------------------------------
# HÀM GỢI Ý MÓN ĂN (PHIÊN BẢN CHỐNG LỖI)
# ------------------------------
def suggest_foods_by_ml(diet_type='any', goal='healthy', target_calories=500, num_suggestions=3, exclude_ids=[]):
    if model is None:
        print("Lỗi: Mô hình ML chưa sẵn sàng.")
        return []

    try:
        # <<< BƯỚC 1: ĐỒNG BỘ HÓA TÊN CỘT ID (Rất quan trọng) >>>
        working_df = df.copy()
        if 'id' not in working_df.columns and 'food_id' in working_df.columns:
            working_df.rename(columns={'food_id': 'id'}, inplace=True)
        elif 'id' not in working_df.columns:
            print("Lỗi nghiêm trọng: DataFrame trong model thiếu cột 'id' hoặc 'food_id'.")
            return []

        # <<< BƯỚC 2: HÀM TÌM KIẾM NỘI BỘ >>>
        def get_suggestions(dataframe, num_to_find, exclusions):
            df_filtered = dataframe.copy()
            if diet_type == 'vegetarian':
                df_filtered = df_filtered[df_filtered['is_vegetarian'] == True]
            if exclusions:
                df_filtered = df_filtered[~df_filtered['id'].isin(exclusions)]

            if df_filtered.empty: return pd.DataFrame()
            
            # Tìm kiếm bằng cách ưu tiên calo phù hợp - đơn giản và hiệu quả
            df_filtered['calorie_diff'] = abs(df_filtered['calories'] - target_calories)
            sorted_candidates = df_filtered.sort_values('calorie_diff')
            
            top_candidates = sorted_candidates.head(min(len(sorted_candidates), num_to_find * 3))
            return top_candidates.sample(n=min(len(top_candidates), num_to_find))

        # <<< BƯỚC 3: LUỒNG LOGIC DỰ PHÒNG >>>
        suggestions_df = get_suggestions(working_df, num_suggestions, exclude_ids)

        # Nếu không tìm đủ, tìm lại không cần loại trừ
        if len(suggestions_df) < num_suggestions:
            print(f"⚠️ Không đủ gợi ý đa dạng ({len(suggestions_df)}/{num_suggestions}), đang tái sử dụng món ăn...")
            fallback_df = get_suggestions(working_df, num_suggestions, []) # Bỏ qua exclude_ids
            final_df = pd.concat([suggestions_df, fallback_df]).drop_duplicates(subset=['id']).head(num_suggestions)
        else:
            final_df = suggestions_df

        # <<< BƯỚC 4: TRẢ VỀ KẾT QUẢ >>>
        return final_df.to_dict(orient='records')

    except Exception as e:
        print(f"Lỗi nghiêm trọng trong hàm suggest_foods_by_ml:")
        # In ra chi tiết lỗi để biết chính xác dòng nào sai
        traceback.print_exc()
        return []

# ------------------------------
# HÀM CHATBOT (Sử dụng OpenAI)
# ------------------------------
def call_openai_for_chat(openai_client: OpenAI, user_id: str, message: str, diet_type: str, goal: str, foods_context: list):
    """
    Gọi API của OpenAI để thực hiện chức năng chatbot tư vấn dinh dưỡng.
    """
    if not openai_client:
        return "Xin lỗi, chức năng chat hiện không khả dụng."
    try:
        openai_client = OpenAI(api_key=CauHinh.OPENAI_API_KEY)
        
        foods_str = ", ".join([f.get('food_name', f.get('name', 'N/A')) for f in foods_context[:5]]) if foods_context else "không có"
        system_prompt = f"""
        Bạn là NutriAI, một trợ lý dinh dưỡng ảo chuyên nghiệp và thân thiện, luôn trả lời bằng tiếng Việt.
        Hãy phân tích yêu cầu của người dùng một cách ngắn gọn và hữu ích dựa trên thông tin sau:
        - ID người dùng: '{user_id}'
        - Mục tiêu của họ: '{goal}' (lose_weight: giảm cân, gain_weight: tăng cân, maintain_weight: giữ cân)
        - Chế độ ăn của họ: '{diet_type}' (vegetarian: ăn chay, any: bất kỳ)
        - Một vài món ăn tham khảo trong hệ thống của chúng ta: {foods_str}.
        Hãy đưa ra lời khuyên, giải thích hoặc gợi ý phù hợp. Luôn giữ thái độ tích cực và khuyến khích.
        Nếu không chắc chắn, hãy thừa nhận điều đó một cách lịch sự.
        
        """
        print(message)
        print(type(message))
        message.insert(0, {"role": "system", "content": system_prompt})
        # response = openai_client.chat.completions.create(
        #     model="gpt-4o-mini",
        #     messages=[
        #         {"role": "system", "content": system_prompt},
        #         {"role": "user", "content": message}
        #     ],
        #     max_tokens=300,
        #     temperature=0.5
        # )
        response = openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=message,
            max_tokens=300,
            temperature=0.5
        )
        return response.choices[0].message.content.strip()
        print("✅ Khởi tạo OpenAI Client thành công!")
    except Exception as e:
    # NẾU CÓ BẤT KỲ LỖI NÀO XẢY RA, KHỐI NÀY SẼ CHẠY
        print(f"❌ Lỗi nghiêm trọng khi khởi tạo OpenAI Client: {e}")
    # >>> VÀ GÁN `openai_client` THÀNH `None` <<<
        openai_client = None
    except Exception as e:
        print(f"Lỗi khi gọi OpenAI API: {e}")
        return "Xin lỗi, tôi đang gặp một sự cố nhỏ. Bạn vui lòng thử lại sau nhé."
        