"""Single-instance lock held for the lifetime of the desktop process."""
from pathlib import Path
import os

class InstanceLock:
    def __init__(self,path):
        self.path=Path(path)
        self.file=None

    def acquire(self):
        f=self.path.open("a+b")
        f.seek(0,2)
        if f.tell()==0:
            f.write(b"0")
            f.flush()
        f.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self.file=f
        return True

    def close(self):
        if self.file:
            self.file.close()
            self.file=None
