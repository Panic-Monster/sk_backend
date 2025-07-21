from sqlalchemy.exc import SQLAlchemyError
from app.models.user import User
from app.utils.exceptions import DatabaseError
# from app.extensions.db_extension import db
from owl_admin.ext import db
class UserService:
    @staticmethod
    def create_user(data: dict) -> User:
        try:
            user = User(
                username=data['username'],
                email=data['email']
            )
            user.password = data['password']  # 自动触发hash
            db.session.add(user)
            db.session.commit()
            return user
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))

    @staticmethod
    def get_user_by_id(user_id: int) -> User:
        return User.query.get_or_404(user_id)

    @staticmethod
    def update_user(user_id: int, data: dict) -> User:
        user = User.query.get_or_404(user_id)
        try:
            if 'username' in data:
                user.username = data['username']
            if 'email' in data:
                user.email = data['email']
            db.session.commit()
            return user
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))

    @staticmethod
    def delete_user(user_id: int) -> None:
        user = User.query.get_or_404(user_id)
        try:
            db.session.delete(user)
            db.session.commit()
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))