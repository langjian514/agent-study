"""数据库初始化脚本"""
import sys
sys.path.insert(0, ".")

from app.core.database import init_db
from app.core.security import get_password_hash
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.models.user import User


def create_admin():
    """创建默认管理员"""
    db_url = settings.DATABASE_URL.replace("sqlite+aiosqlite:///", "sqlite:///")
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()

    try:
        existing = session.query(User).filter(User.username == "admin").first()
        if not existing:
            admin = User(
                username="admin",
                hashed_password=get_password_hash("admin123"),
                display_name="系统管理员",
                role="admin",
                department="",
                is_active=True,
            )
            session.add(admin)
            session.commit()
            print("[OK] 默认管理员创建成功 (admin / admin123)")
        else:
            print("[OK] 管理员账户已存在")
    finally:
        session.close()


def main():
    print("=" * 50)
    print("企业智能问答知识库系统 - 数据库初始化")
    print("=" * 50)

    print("\n[Step 1/2] 创建数据库表...")
    init_db()
    print("[OK] 数据库表创建完成")

    print("\n[Step 2/2] 创建默认账户...")
    create_admin()

    print("\n" + "=" * 50)
    print("初始化完成!")
    print("默认管理员: admin / admin123")
    print("=" * 50)


if __name__ == "__main__":
    main()
