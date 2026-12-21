from kba.settings import Settings


def write(path, text):
    path.write_text(text)
    return path


def test_env_file_overrides_config_and_environment_overrides_both(tmp_path, monkeypatch):
    config = write(tmp_path / "config.env", "RHOKP_URL=http://config\nRHOKP_SOLR_URL=http://solr\nJUDGE_MODEL=a\n")
    secrets = write(tmp_path / ".env", "JUDGE_MODEL=b\nJUDGE_API_KEY=k1\n")
    monkeypatch.delenv("JUDGE_MODEL", raising=False)
    s = Settings(_env_file=(config, secrets))
    assert (s.rhokp_url, s.judge_model) == ("http://config", "b")
    monkeypatch.setenv("JUDGE_MODEL", "c")
    assert Settings(_env_file=(config, secrets)).judge_model == "c"


def test_secrets_are_masked(tmp_path, monkeypatch):
    for k in ("JUDGE_API_KEY", "SMALL_LLM_API_KEY"):
        monkeypatch.delenv(k, raising=False)
    config = write(tmp_path / "config.env", "RHOKP_URL=u\nRHOKP_SOLR_URL=s\n")
    secrets = write(tmp_path / ".env", "JUDGE_API_KEY=sk-very-secret\nSMALL_LLM_API_KEY=sk-other\n")
    s = Settings(_env_file=(config, secrets))
    assert "sk-" not in repr(s) and "sk-" not in str(s)
    assert s.judge_api_key.get_secret_value() == "sk-very-secret"
