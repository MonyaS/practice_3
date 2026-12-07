from sqlalchemy import URL, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USERNAME

# URL.create escapes the password, so special characters in DATABASE_URL / DB_PASSWORD are safe.
DATABASE_URI = URL.create(
    "postgresql+psycopg",
    username=DB_USERNAME,
    password=DB_PASSWORD,
    host=DB_HOST,
    port=int(DB_PORT),
    database=DB_NAME,
)

engine = create_engine(
    DATABASE_URI,
    pool_pre_ping=True,
    pool_recycle=1800,
    pool_size=5,
    max_overflow=10,
    connect_args={"connect_timeout": 10},
)

Base = declarative_base()
Session = sessionmaker(bind=engine)
