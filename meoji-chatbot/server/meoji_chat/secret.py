import os
from pathlib import Path
import secrets
import tempfile
import time


def load_secret(path):
    """Publish a complete key atomically without replacing another process's key."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        fd, temporary = tempfile.mkstemp(dir=path.parent, prefix='.session-')
        try:
            with os.fdopen(fd, 'w') as stream:
                stream.write(secrets.token_hex(32))
                stream.flush()
                os.fsync(stream.fileno())
            try:
                if os.name == 'nt':
                    # Windows rename is atomic and refuses an existing destination.
                    os.rename(temporary, path)
                else:
                    os.link(temporary, path)
            except FileExistsError:
                pass
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    for attempt in range(20):
        try:
            value = path.read_text().strip()
            break
        except PermissionError:
            # Windows denies reads for a moment while another process renames the key in.
            if os.name != 'nt' or attempt == 19:
                raise
            time.sleep(0.01)
    if len(value) < 32:
        raise RuntimeError('Existing CHAT session key is invalid; restore it or set CHAT_SECRET_KEY.')
    return value
