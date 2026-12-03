import os
import sys

# Windows Smart App Control blocks SQLAlchemy's unsigned compiled extensions;
# its pure-Python fallback behaves the same.
if sys.platform == "win32":
    os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT_RUNTIME", "1")
