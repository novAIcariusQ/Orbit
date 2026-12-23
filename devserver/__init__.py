"""The real API on made-up data: no PostgreSQL, Redis, GitHub or SMTP needed.

    python -m devserver

Routes, validation, permissions and the Cyrillic guard are the production ones;
only the classes in app/services/ are replaced by in-memory versions. Everything
is lost on restart. Never deploy this package.
"""
