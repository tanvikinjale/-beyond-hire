def test_migrations_match_the_models(app):
    """Fails when app/core/models.py was changed without a migration. Then run: alembic revision --autogenerate -m "what changed" """
    from alembic import command
    from alembic.config import Config
    from conftest import ROOT
    command.check(Config(str(ROOT / "alembic.ini")))
