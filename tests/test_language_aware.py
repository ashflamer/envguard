"""Language-aware matching: JS template literals are not shell, and a name
containing "secret" is not a credential unless the value looks secret-shaped."""

from pathlib import Path

from envguard.scanner import scan_text
from envguard.secrets import _looks_secret_shaped, scan_line_for_secrets


def _names(text, filename):
    return [r.name for r in scan_text(text, Path(filename))]


# --- env references: ${...} is shell-only, JS has its own syntaxes ---


def test_js_template_literal_is_not_an_env_var():
    js = "const msg = `level ${MAX_LEVEL} reached (+${NG_PLUS_SECRET})`;\n"
    assert _names(js, "game.js") == []


def test_js_dot_property_and_computed_string():
    js = "const a = process.env.API_URL;\nconst b = process.env[\"PORT\"];\n"
    assert _names(js, "app.ts") == ["API_URL", "PORT"]


def test_js_destructured_env_single_line_and_renamed():
    js = "const { API_KEY, PORT: localPort, LOG_LEVEL } = process.env;\n"
    assert _names(js, "app.js") == ["API_KEY", "PORT", "LOG_LEVEL"]


def test_js_destructured_env_multiline():
    js = "const {\n  API_KEY,\n  DB_HOST,\n  ...rest\n} = process.env;\n"
    assert _names(js, "app.js") == ["API_KEY", "DB_HOST"]


def test_vite_computed_string():
    js = "const key = import.meta.env[\"VITE_PUBLIC_KEY\"];\n"
    refs = scan_text(js, Path("app.mjs"))
    assert [r.name for r in refs] == ["VITE_PUBLIC_KEY"]
    assert refs[0].flavor == "vite"


def test_shell_context_keeps_dollar_brace_and_plain_dollar():
    sh = "#!/bin/sh\necho ${DEPLOY_ENV:-dev} $HOME/$USER\n"
    assert _names(sh, "deploy.sh") == ["DEPLOY_ENV", "HOME", "USER"]


def test_yaml_dollar_brace_is_no_longer_a_shell_read():
    yaml = "env:\n  - name: ${HARDCODED}\n"
    assert _names(yaml, "deployment.yaml") == []


def test_python_fstring_interpolation_is_not_an_env_var():
    py = "label = f\"${REDIS_URL} is set\"\n"
    assert _names(py, "app.py") == []


# --- secret values: shape beats name ---


def test_word_like_values_are_not_credentials():
    assert not _looks_secret_shaped("complete")
    assert not _looks_secret_shaped("ng_plus_secret")
    assert not _looks_secret_shaped("unlock_all_levels")
    assert not _looks_secret_shaped("hunter2")
    assert not _looks_secret_shaped("1234567812345678")


def test_token_shaped_values_are_credentials():
    assert _looks_secret_shaped("Zx9Qw2Lm8Rt4Vb7Np1Kd6Hs3")
    assert _looks_secret_shaped("g7Xk9Qm2Vb8Ld4Zf1Nh6")


def test_ng_plus_secret_assignment_is_not_flagged():
    hits = scan_line_for_secrets('ng_plus_secret = "complete"', Path("config.py"), 1)
    assert hits == []


def test_real_secret_value_still_flagged():
    hits = scan_line_for_secrets("API_SECRET = 'Zx9Qw2Lm8Rt4Vb7Np1Kd6Hs3'", Path("config.py"), 1)
    assert len(hits) == 1
    assert hits[0].confidence == "high"
