from alembic import context
from sqlalchemy import create_engine, pool

from src.core.config import get_settings
from src.core.db import Base

# Import mọi models để đăng ký vào Base.metadata
import src.core.models  # noqa: F401
import src.modules.identity.models  # noqa: F401
import src.modules.care.models  # noqa: F401
import src.modules.observation.models  # noqa: F401
import src.modules.screening.models  # noqa: F401
import src.modules.cases.models  # noqa: F401
import src.modules.notifications.models  # noqa: F401
import src.modules.knowledge.models  # noqa: F401
import src.modules.cache.models  # noqa: F401
import src.modules.assistant.models  # noqa: F401
import src.modules.assistant.planning.models  # noqa: F401

config = context.config
target_metadata = Base.metadata
URL = get_settings().database_url


def run_migrations_offline() -> None:
    context.configure(url=URL, target_metadata=target_metadata, literal_binds=True, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(URL, poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
