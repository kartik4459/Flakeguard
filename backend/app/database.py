import os
from pathlib import Path
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import URL, create_engine, event
from sqlalchemy.orm import Session

from .models import Base
from .config import ROOT


def session(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(session)]


def data_directory():
    directory = Path(os.environ.get("FLAKEGUARD_DATA_DIR") or ROOT / ".flakeguard").resolve()
    if directory.is_relative_to((ROOT / "frontend").resolve()):
        raise ValueError("Choose a data directory outside the frontend.")
    return directory


def open_database(directory):
    directory.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(directory / "platform.sqlite3")), hide_parameters=True)

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    return engine
