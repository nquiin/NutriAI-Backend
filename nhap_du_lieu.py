# file: backend/nhap_du_lieu.py
import psycopg2
import json
from cau_hinh import CauHinh

def import_foods_from_json():
    """
    Đọc dữ liệu từ file foods.json và nhập vào database PostgreSQL.
    Script này an toàn để chạy lại nhiều lần:
    - Tự tạo bảng nếu chưa có với cấu trúc CHUẨN.
    - Dùng ON CONFLICT(name) để cập nhật món ăn đã tồn tại thay vì báo lỗi.
    """
    conn = None
    cur = None
    
    try:
        # 1. KẾT NỐI TỚI POSTGRESQL
        conn = psycopg2.connect(
            host=CauHinh.POSTGRES_HOST,
            port=CauHinh.POSTGRES_PORT,
            database=CauHinh.POSTGRES_DB,
            user=CauHinh.POSTGRES_USER,
            password=CauHinh.POSTGRES_PASSWORD
        )
        cur = conn.cursor()
        print("✅ Kết nối PostgreSQL thành công.")

        # 2. TẠO BẢNG (NẾU CHƯA TỒN TẠI) - PHIÊN BẢN SỬA LỖI
        #    - food_id SERIAL PRIMARY KEY: Để ID tự động tăng, không cần quản lý thủ công.
        #    - name VARCHAR(255) NOT NULL UNIQUE: ĐÂY LÀ SỬA LỖI CHO ON CONFLICT.
        #    - Thêm cột updated_at.
        cur.execute("""
            CREATE TABLE IF NOT EXISTS foods (
                food_id SERIAL PRIMARY KEY,
                name VARCHAR(255) NOT NULL UNIQUE,
                calories REAL,
                protein REAL,
                fat REAL,
                carbs REAL,
                category VARCHAR(255),
                is_vegetarian BOOLEAN,
                description TEXT DEFAULT '',
                source VARCHAR(255) DEFAULT '',
                created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
            )
        """)
        print("✅ Bảng 'foods' đã sẵn sàng với cấu trúc đúng.")
        
        # 3. ĐỌC DỮ LIỆU TỪ FILE JSON
        with open('foods.json', 'r', encoding='utf-8') as f:
            data = json.load(f)
        print(f"✅ Đọc thành công {len(data)} món ăn từ foods.json.")

        # 4. CHÈN HOẶC CẬP NHẬT DỮ LIỆU (UPSERT) - PHIÊN BẢN SỬA LỖI
        insert_count = 0
        for item in data:
            # - Bỏ 'food_id' ra khỏi câu lệnh INSERT vì nó sẽ tự tăng.
            # - Dùng ON CONFLICT(name) vì ta đã thêm ràng buộc UNIQUE cho cột 'name'.
            cur.execute("""
                INSERT INTO foods (name, calories, protein, fat, carbs, category, is_vegetarian)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (name) DO UPDATE SET
                    calories = EXCLUDED.calories,
                    protein = EXCLUDED.protein,
                    fat = EXCLUDED.fat,
                    carbs = EXCLUDED.carbs,
                    category = EXCLUDED.category,
                    is_vegetarian = EXCLUDED.is_vegetarian,
                    updated_at = CURRENT_TIMESTAMP
            """, (
                item.get('name'),
                item.get('calories'),
                item.get('protein'),
                item.get('fat'),
                item.get('carbs'),
                item.get('category'),
                item.get('is_vegetarian', False)
            ))
            insert_count += 1
            
        # 5. COMMIT CÁC THAY ĐỔI
        conn.commit()
        print(f"✅ Đã thêm hoặc cập nhật thành công {insert_count} món ăn!")

    except psycopg2.Error as db_error:
        print(f"❌ Đã xảy ra lỗi Database: {db_error}")
        if conn:
            conn.rollback()
    except Exception as e:
        print(f"❌ Đã xảy ra lỗi không xác định: {e}")
        if conn:
            conn.rollback()
            
    finally:
        # 6. ĐÓNG KẾT NỐI
        if cur:
            cur.close()
        if conn:
            conn.close()
        print("ℹ️ Đã đóng kết nối database.")

if __name__ == '__main__':
    import_foods_from_json()
