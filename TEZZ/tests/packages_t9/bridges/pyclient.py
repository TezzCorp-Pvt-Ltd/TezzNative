"""Load the generated CPython extension in an isolated child process."""
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

path = Path(sys.argv[1]).resolve(strict=True)
spec = spec_from_file_location("tn_providers", path)
provider = module_from_spec(spec)
spec.loader.exec_module(provider)
assert Path(provider.__file__).resolve() == path
assert not hasattr(provider, "preflight") and not hasattr(provider, "validate")
assert provider.negotiate(-7) == 65536 and provider.negotiate(65537) == 65537
assert provider.minimum(14) == -7 and provider.minimum(28) == 65537
assert provider.rights(35) == 32 and provider.rights(38) == 2
assert provider.pending(17, -8) is True and provider.pending(17, -9) is False
assert provider.status(12, -(1 << 63)) == 0
assert provider.status(40, -7) == -7
for invalid, error in ((1 << 63, OverflowError), (-(1 << 63)-1, OverflowError), ("1", TypeError)):
    try:
        provider.minimum(invalid)
    except error:
        pass
    else:
        raise AssertionError("invalid signed argument accepted")
print(json.dumps([[n, provider.minimum(n), provider.extension(n), provider.rights(n)]
                  for n in range(43)]))
