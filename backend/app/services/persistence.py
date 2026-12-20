from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session


class PersistenceConflict(Exception):
    pass


def commit_session(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise PersistenceConflict from exc
    except SQLAlchemyError:
        db.rollback()
        raise
