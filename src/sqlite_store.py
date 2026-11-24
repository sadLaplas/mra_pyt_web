"""SQLAlchemy ORM, SQLite и преобразование записей в кортежи."""

from sqlalchemy import Column, ForeignKey, Integer, String, create_engine
from sqlalchemy import URL, delete, event, select
from sqlalchemy.orm import Session, declarative_base


Base = declarative_base()


class User(Base):
    """Пользователь и его платформа."""

    __tablename__ = "user"
    key = Column(Integer, primary_key=True)
    timestamp = Column(Integer, nullable=False)
    platform = Column(String, nullable=False)


class Message(Base):
    """Задание генерации и его состояние."""

    __tablename__ = "message"
    key = Column(Integer, primary_key=True)
    timestamp = Column(Integer, nullable=False)
    data = Column(String, nullable=False)
    user = Column(Integer, ForeignKey("user.key"), nullable=False)
    stage = Column(String, nullable=False)
    enqueued = Column(Integer, nullable=False)


class Output(Base):
    """Результат выполнения задания."""

    __tablename__ = "output"
    key = Column(Integer, primary_key=True)
    timestamp = Column(Integer, nullable=False)
    response = Column(String, nullable=False)
    stage = Column(String, nullable=False)
    error = Column(String, nullable=False)
    message = Column(Integer, ForeignKey("message.key"), nullable=False)
    cache_hit = Column(Integer, nullable=False)


ENTITIES = (User, Message, Output)


def enable_foreign_keys(connection, record):
    """Включить проверку ссылок для каждого соединения SQLite."""
    connection.execute("PRAGMA foreign_keys=ON")


def connect_store(path):
    """Открыть базу и создать отсутствующие таблицы."""
    engine = create_engine(URL.create("sqlite", database=str(path)))
    event.listen(engine, "connect", enable_foreign_keys)
    Base.metadata.create_all(engine)
    return engine


def read_store(engine):
    """Прочитать записи ORM в виде кортежей."""
    data = {}
    with Session(engine) as session:
        for entity in ENTITIES:
            fields = tuple(entity.__table__.columns.keys())
            rows = session.scalars(select(entity).order_by(entity.key))
            data[entity.__tablename__] = [
                tuple(getattr(row, field) for field in fields) for row in rows
            ]
    return data


def write_store(engine, data):
    """Сохранить согласованный снимок таблиц одной транзакцией."""
    with Session(engine) as session, session.begin():
        for entity in reversed(ENTITIES):
            session.execute(delete(entity))
        for entity in ENTITIES:
            fields = tuple(entity.__table__.columns.keys())
            session.add_all(
                entity(**dict(zip(fields, row)))
                for row in data[entity.__tablename__]
            )
            session.flush()
