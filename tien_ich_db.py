# file: backend/tien_ich_db.py
import psycopg2
from firebase_admin import firestore
from datetime import datetime
from cau_hinh import CauHinh

def get_db_connection():
    """Tạo và trả về một kết nối tới PostgreSQL."""
    conn = psycopg2.connect(
        host=CauHinh.POSTGRES_HOST,
        port=CauHinh.POSTGRES_PORT,
        database=CauHinh.POSTGRES_DB,
        user=CauHinh.POSTGRES_USER,
        password=CauHinh.POSTGRES_PASSWORD
    )
    return conn

def get_user_profile_from_firebase(db_client, user_id):
    """Lấy thông tin hồ sơ người dùng từ Firebase Firestore."""
    try:
        doc_ref = db_client.collection('users').document(user_id)
        doc = doc_ref.get()
        return doc.to_dict() if doc.exists else None
    except Exception as e:
        print(f"❌ Lỗi khi lấy hồ sơ người dùng từ Firebase: {e}")
        return None

def save_chat_session_to_firebase(db_client, user_id, user_message, ai_reply):
    """Lưu lịch sử cuộc trò chuyện vào Firebase Firestore."""
    try:
        today = datetime.now().strftime('%Y-%m-%d')
        # Tạo ID session duy nhất cho mỗi người dùng mỗi ngày
        session_id = f"{user_id}_{today}"
        session_ref = db_client.collection('chat_sessions').document(session_id)

        new_message_entry = [
            {"role": "user", "content": user_message, "timestamp": datetime.now().isoformat()},
            {"role": "assistant", "content": ai_reply, "timestamp": datetime.now().isoformat()}
        ]

        if session_ref.get().exists:
            # Nếu session của ngày hôm nay đã tồn tại, cập nhật thêm tin nhắn
            session_ref.update({"messages": firestore.ArrayUnion(new_message_entry)})
        else:
            # Nếu chưa có, tạo mới session
            session_ref.set({
                "user_id": user_id,
                "date": today,
                "messages": new_message_entry,
                "created_at": datetime.now().isoformat()
            })
        print(f"✅ Đã lưu phiên chat cho người dùng: {user_id}")
    except Exception as e:
        print(f"❌ Lỗi khi lưu phiên chat vào Firebase: {e}")

def get_foods_from_postgres(diet_type='any', max_calories=5000, limit=20):
    """Lấy danh sách món ăn từ PostgreSQL với các điều kiện lọc."""
    query = """
        SELECT food_id, name, calories, protein, fat, carbs, category, is_vegetarian 
        FROM foods
        WHERE calories <= %s
    """
    params = [max_calories]
    
    if diet_type == 'vegetarian':
        query += " AND is_vegetarian = TRUE"
    elif diet_type == 'non-vegetarian': # Chế độ ăn mặn
        query += " AND is_vegetarian = FALSE"
        
    # Sắp xếp ngẫu nhiên và giới hạn số lượng kết quả
    query += " ORDER BY RANDOM() LIMIT %s"
    params.append(limit)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(query, tuple(params))
            
            # Lấy tên các cột từ con trỏ
            colnames = [desc[0] for desc in cur.description]
            
            # Chuyển đổi kết quả thành danh sách các dictionary
            foods = [dict(zip(colnames, row)) for row in cur.fetchall()]
            return foods
    except Exception as e:
        print(f"❌ Lỗi khi lấy món ăn từ PostgreSQL: {e}")
        return [] # Trả về danh sách rỗng nếu có lỗi
    finally:
        if conn:
            conn.close()