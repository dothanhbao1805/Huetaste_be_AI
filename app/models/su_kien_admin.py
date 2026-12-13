import uuid

from sqlalchemy import BigInteger, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UUIDChar36


class MocSuKienAdmin(Base):
    __tablename__ = "MocSuKienAdmin"

    idMocSuKienAdmin: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    soThuTu: Mapped[int] = mapped_column(BigInteger, nullable=False)


class SuKienAdmin(Base):
    __tablename__ = "SuKienAdmin"

    idSuKienAdmin: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=False)
    loai: Mapped[str] = mapped_column(String(32), nullable=False)
    idBaoCao: Mapped[uuid.UUID] = mapped_column(UUIDChar36, nullable=False)
