# file: backend/huan_luyen_model.py
import pandas as pd
import joblib
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import StandardScaler
from tien_ich_db import get_foods_from_postgres

MODEL_FILE_PATH = 'food_model.pkl'

def train_and_save_model():
    """
    Lấy dữ liệu món ăn từ PostgreSQL, chuẩn hóa dữ liệu, huấn luyện mô hình KNN,
    và đóng gói mọi thứ (model, scaler, dataframe, features) vào một file .pkl duy nhất.
    """
    print("🚀 Bắt đầu quá trình huấn luyện và đóng gói mô hình...")

    # 1. LẤY DỮ LIỆU
    # Lấy toàn bộ dữ liệu để huấn luyện
    all_foods = get_foods_from_postgres(limit=10000) 
    if not all_foods:
        print("❌ LỖI: Không có dữ liệu món ăn để huấn luyện. Vui lòng chạy 'nhap_du_lieu.py' trước.")
        return

    print(f"✅ Lấy thành công {len(all_foods)} món ăn từ database.")
    
    # 2. CHUYỂN DỮ LIỆU THÀNH DATAFRAME CỦA PANDAS
    df = pd.DataFrame(all_foods)
    
    # 3. CHUẨN BỊ DỮ LIỆU CHO MÔ HÌNH
    # Các đặc trưng (features) được sử dụng để so sánh sự tương đồng giữa các món ăn
    features = ['calories', 'protein', 'fat', 'carbs', 'is_vegetarian']
    # Xử lý các giá trị rỗng (nếu có) bằng cách thay thế bằng 0
    df_features = df[features].fillna(0) 

    # 4. CHUẨN HÓA DỮ LIỆU (SCALING) - BƯỚC CỰC KỲ QUAN TRỌNG
    # KNN rất nhạy cảm với thang đo của dữ liệu. Cần đưa tất cả về cùng một thang đo (thường là từ -1 đến 1).
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df_features)
    print("✅ Đã chuẩn hóa dữ liệu thành công.")

    # 5. HUẤN LUYỆN MÔ HÌNH
    # n_neighbors=20: tìm 20 món ăn gần nhất để có nhiều lựa chọn hơn khi lọc ở bước gợi ý
    model = NearestNeighbors(n_neighbors=20, algorithm='ball_tree')
    model.fit(X_scaled)
    print("✅ Huấn luyện mô hình KNN thành công!")

    # 6. ĐÓNG GÓI TẤT CẢ VÀO MỘT ĐỐI TƯỢNG DICTIONARY
    # Việc này đảm bảo khi dự đoán, chúng ta dùng chính xác scaler và thứ tự features đã dùng khi huấn luyện.
    model_package = {
        'model': model,
        'scaler': scaler,
        'df': df,          # Lưu lại dataframe gốc để truy xuất thông tin món ăn
        'features': features # Lưu lại danh sách features để đảm bảo đúng thứ tự
    }

    # 7. LƯU GÓI DỮ LIỆU BẰNG JOBLIB
    joblib.dump(model_package, MODEL_FILE_PATH)
    print(f"🎉 Đã đóng gói và lưu tất cả vào file: '{MODEL_FILE_PATH}'")

if __name__ == '__main__':
    train_and_save_model()