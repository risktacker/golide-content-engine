# makes a lock for material going IN: the private half stays in our own storage, only the public half leaves
import subprocess, sys
from pathlib import Path
sys.path.insert(0, "src")
from golide_engine.goclip.pro_edit import _put, _store
out = Path("lab/out"); out.mkdir(parents=True, exist_ok=True)
subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:3072", "-out", "in.pem"], check=True, capture_output=True)
subprocess.run(["openssl", "pkey", "-in", "in.pem", "-pubout", "-out", str(out / "in.pub")], check=True)
_put(_store(), Path("in.pem"), "temp/goclip/lab/in.pem", "application/octet-stream"); print("LOCK READY")
