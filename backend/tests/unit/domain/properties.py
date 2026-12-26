"""How the generated tests run: always the same examples, fewer of them under mutation."""

import os

from hypothesis import HealthCheck, settings

EXAMPLES = 40 if os.environ.get("V2R_MUTATION") else 400
settings.register_profile(
    "rules",
    max_examples=EXAMPLES,
    deadline=None,
    derandomize=True,  # the same examples in CI and here
    database=None,
    suppress_health_check=[HealthCheck.too_slow],
)
RULES = settings.get_profile("rules")
