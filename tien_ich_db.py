# file: backend/tien_ich_db.py
import psycopg2
from firebase_admin import firestore
from datetime import datetime
from cau_hinh import CauHinh
from datetime import datetime, timedelta 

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

def save_chat_session_to_firebase(db, user_id, conversation_id, user_message, ai_response):
    """
    Lưu một cặp tin nhắn (user và AI) vào một cuộc hội thoại cụ thể.
    Cấu trúc được sửa lại: 
    chat_sessions/{conversation_id}
    Trong đó mỗi document chứa thông tin user và một sub-collection 'messages'.
    """
    try:
        # Bước 1: Tham chiếu đến document của cuộc hội thoại trong collection 'chat_sessions'
        convo_ref = db.collection('chat_sessions').document(conversation_id)

        # Bước 2: Cập nhật thông tin của cuộc hội thoại
        convo_ref.set({
            'user_id': user_id,
            'last_updated': firestore.SERVER_TIMESTAMP
        }, merge=True)
        
        # Bước 3: Tạo một document mới cho tin nhắn trong sub-collection 'messages'
        message_ref = convo_ref.collection('messages').document() # .document() sẽ tự tạo ID
        
        # Bước 4: Chuẩn bị dữ liệu tin nhắn
        message_data = [
            {'role': 'user', 'content': user_message, 'timestamp': firestore.SERVER_TIMESTAMP},
            {'role': 'assistant', 'content': ai_response, 'timestamp': firestore.SERVER_TIMESTAMP}
        ]
        
        user_message_ref = convo_ref.collection('messages').add({
            'role': 'user',
            'content': user_message,
            'timestamp': firestore.SERVER_TIMESTAMP
        })
        
        ai_message_ref = convo_ref.collection('messages').add({
            'role': 'assistant',
            'content': ai_response,
            'timestamp': firestore.SERVER_TIMESTAMP
        })
        print(f"✅ Đã lưu phiên chat cho người dùng: {user_id}")
    except Exception as e:
        print(f"❌ Lỗi khi lưu phiên chat vào Firebase: {e}")
# DÁN HÀM MỚI NÀY VÀO CUỐI FILE tien_ich_db.py

def search_foods_in_postgres(search_query):
    """
    Tìm kiếm món ăn trong database PostgreSQL dựa trên tên.
    Sử dụng ILIKE để tìm kiếm không phân biệt chữ hoa/thường.
    """
    conn = None
    if not search_query:
        return []
    
    try:
        conn = get_db_connection()
        cur = conn.cursor()
        
        # Tạo pattern để tìm kiếm bất kỳ vị trí nào trong tên
        # Ví dụ: 'phở' -> '%phở%'
        search_pattern = f"%{search_query}%"
        
        # Sử dụng `name AS food_name` để đồng bộ với các hàm khác
        query = """
            SELECT 
                food_id as id, 
                name AS food_name, 
                calories, 
                protein, 
                fat, 
                carbs, 
                category, 
                is_vegetarian 
            FROM foods
            WHERE name ILIKE %s
            LIMIT 50; 
        """ # Giới hạn 50 kết quả để tránh quá tải
        
        cur.execute(query, (search_pattern,))
        
        colnames = [desc[0] for desc in cur.description]
        results = [dict(zip(colnames, row)) for row in cur.fetchall()]
        
        cur.close()
        return results
    except Exception as e:
        print(f"Lỗi khi tìm kiếm món ăn trong PostgreSQL: {e}")
        return None
    finally:
        if conn:
            conn.close()

def get_foods_from_postgres(diet_type='any', max_calories=5000, limit=20):
    """Lấy danh sách món ăn từ PostgreSQL với các điều kiện lọc."""
    query = """
        SELECT food_id as id, name AS food_name, calories, protein, fat, carbs, category, is_vegetarian 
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

def get_foods_from_postgres_as_dataframe():
    conn = None
    try:
        conn = get_db_connection()
        # <<< SỬA ĐỔI 2: Thay `id` bằng `food_id` >>>
        query = "SELECT food_id AS id, name AS food_name, calories, protein, fat, carbs, category, is_vegetarian FROM foods"
        df = pd.read_sql_query(query, conn)
        return df
    except Exception as e:
        print(f"Lỗi khi chuyển đổi PostgreSQL sang DataFrame: {e}")
        return pd.DataFrame() # Trả về DataFrame rỗng nếu có lỗi
    finally:
        if conn:
            conn.close()

def log_meal_to_firebase(db, user_id, food_data):
    """Lưu một bữa ăn vào sub-collection 'meal_history' của người dùng."""
    try:
        # Tạo một document mới với ID tự động trong sub-collection
        meal_log_ref = db.collection('users').document(user_id).collection('meal_history').document()
        
        log_entry = {
            'food_details': food_data, # Lưu toàn bộ thông tin món ăn
            'logged_at': datetime.utcnow() # Dùng thời gian UTC để chuẩn hóa
        }
        meal_log_ref.set(log_entry)
        return True
    except Exception as e:
        print(f"Lỗi khi lưu lịch sử bữa ăn vào Firebase: {e}")
        return False

def get_meal_history_from_firebase(db, user_id, time_range='day'):
    """Lấy lịch sử bữa ăn từ Firebase theo ngày hoặc tuần."""
    try:
        now = datetime.utcnow()
        if time_range == 'week':
            # Lấy dữ liệu từ 7 ngày trước đến bây giờ
            start_date = now - timedelta(days=7)
        else: # Mặc định là 'day'
            # Lấy dữ liệu từ đầu ngày hôm nay đến bây giờ
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)

        history_query = db.collection('users').document(user_id).collection('meal_history') \
            .where('logged_at', '>=', start_date) \
            .order_by('logged_at', direction='DESCENDING') \
            .stream()

        history = []
        for doc in history_query:
            doc_data = doc.to_dict()
            # Chuyển đổi timestamp thành chuỗi để gửi qua JSON
            doc_data['logged_at'] = doc_data['logged_at'].isoformat()
            history.append(doc_data)
        
        return history
    except Exception as e:
        print(f"Lỗi khi lấy lịch sử bữa ăn từ Firebase: {e}")
        return None