import uuid
from datetime import datetime

from sqlalchemy import TIMESTAMP, ForeignKey, LargeBinary, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.types import UUIDChar36


class VectorNoiDung(Base):
    __tablename__ = "VectorNoiDung"
    __table_args__ = (
        UniqueConstraint("idMonAn", name="uq_vector_monan"),
        UniqueConstraint("idDiaDiem", name="uq_vector_diadiem"),
    )

    idVectorNoiDung: Mapped[uuid.UUID] = mapped_column(UUIDChar36, primary_key=True, default=uuid.uuid4)
    idMonAn: Mapped[uuid.UUID | None] = mapped_column(
        UUIDChar36, ForeignKey("MonAn.idMonAn", name="fk_vector_monan", ondelete="CASCADE", onupdate="CASCADE")
    )
    idDiaDiem: Mapped[uuid.UUID | None] = mapped_column(
        UUIDChar36, ForeignKey("DiaDiem.idDiaDiem", name="fk_vector_diadiem", ondelete="CASCADE", onupdate="CASCADE")
    )
    maBam: Mapped[str] = mapped_column(String(64), nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    vector: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    ngayCapNhat: Mapped[datetime] = mapped_column(
        TIMESTAMP, nullable=False, server_default=func.now(), onupdate=func.now()
    )
