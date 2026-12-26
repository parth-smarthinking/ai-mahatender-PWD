"""The words of a scanned page and where they stand, so that a page is read only once."""

import uuid
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class PageWords(Base):
    """One page of an uploaded file as one text reader read it
    (app/modules/documents/page_words.py). It is deleted with the file."""

    __tablename__ = "page_words"

    document_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), primary_key=True
    )
    page: Mapped[int] = mapped_column(primary_key=True)
    reader: Mapped[str] = mapped_column(String(40), primary_key=True)  # "tesseract:mar+eng"
    # [[text, left, top, right, bottom, line], ...]; the places are shares (0-1) of the page
    words: Mapped[list[list[Any]]] = mapped_column(JSONB)
