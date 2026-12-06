from pathlib import Path

import pytest

from src.application.messages import DocumentKind
from src.entrypoints.secrets import config_dir, local_environment, read_env_file, ssm_parameters
from src.entrypoints.settings import ConfigurationError, Settings

SECRETS = {"NOTION_API_SECRET": "secret-notion-fictif", "MAIL_PERSO": "owner@example.com"}


def test_settings_read_secrets_from_the_given_variables():
    settings = Settings.from_environment(SECRETS, token_file=Path("/tmp/token.json"))
    assert settings.notion_token == "secret-notion-fictif"
    assert settings.owner_email == "owner@example.com"
    assert set(settings.template_ids) == set(DocumentKind)
    assert settings.google_token_file == Path("/tmp/token.json")


def test_secrets_never_appear_in_the_settings_repr():
    settings = Settings.from_environment({**SECRETS, "GOOGLE_TOKEN_JSON": '{"refresh_token": "r-fictif"}'})
    assert "secret-notion-fictif" not in repr(settings)
    assert "r-fictif" not in repr(settings)


@pytest.mark.parametrize("missing", ["NOTION_API_SECRET", "MAIL_PERSO"])
def test_missing_secret_is_reported_by_name(missing):
    env = dict(SECRETS)
    del env[missing]
    with pytest.raises(ConfigurationError, match=missing):
        Settings.from_environment(env)


def test_env_file_parsing(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text('# secrets\n\nNOTION_API_SECRET="abc=def"\nexport MAIL_PERSO=a@example.com\nligne invalide\n')
    assert read_env_file(env_file) == {"NOTION_API_SECRET": "abc=def", "MAIL_PERSO": "a@example.com"}
    assert read_env_file(tmp_path / "absent") == {}


def test_real_environment_variables_take_precedence_over_the_env_file(tmp_path):
    (tmp_path / ".env").write_text("MAIL_PERSO=fichier@example.com\nNOTION_API_SECRET=fichier\n")
    merged = local_environment(tmp_path, environ={"MAIL_PERSO": "env@example.com"})
    assert merged == {"MAIL_PERSO": "env@example.com", "NOTION_API_SECRET": "fichier"}


def test_config_dir_can_be_overridden():
    assert config_dir({"BAUX_CONFIG_DIR": "/srv/baux"}) == Path("/srv/baux")
    assert config_dir({}).name == "baux-generateur"


class FakeSsm:
    def __init__(self, pages):
        self.pages, self.requests = list(pages), []

    def get_parameters_by_path(self, **request):
        self.requests.append(request)
        return self.pages.pop(0)


def test_ssm_parameters_are_decrypted_paginated_and_named_after_their_last_segment():
    ssm = FakeSsm([
        {"Parameters": [{"Name": "/baux-generateur/NOTION_API_SECRET", "Value": "n"}], "NextToken": "t1"},
        {"Parameters": [{"Name": "/baux-generateur/GOOGLE_TOKEN_JSON", "Value": "{}"}]},
    ])
    assert ssm_parameters("/baux-generateur/", client=ssm) == {"NOTION_API_SECRET": "n", "GOOGLE_TOKEN_JSON": "{}"}
    assert ssm.requests[0] == {"Path": "/baux-generateur/", "WithDecryption": True}
    assert ssm.requests[1]["NextToken"] == "t1"


def test_historical_entry_points_still_exist():
    import main

    assert callable(main.lambda_handler) and callable(main.main)


ZOHO_ENV = {
    "ZOHO_ACCOUNTS_URL": "https://accounts.example.com",
    "ZOHO_SIGN_URL": "https://sign.example.com",
    "ZOHO_CLIENT_ID": "id-fictif",
    "ZOHO_CLIENT_SECRET": "secret-fictif",
    "ZOHO_REFRESH_TOKEN": "refresh-fictif",
}


def test_zoho_credentials_come_from_the_sign_project_env_and_stay_out_of_the_repr():
    from src.entrypoints.composition import zoho_credentials

    credentials = zoho_credentials(ZOHO_ENV)
    assert credentials.sign_url == "https://sign.example.com"
    assert not any(secret in repr(credentials) for secret in ("id-fictif", "secret-fictif", "refresh-fictif"))
    with pytest.raises(ValueError, match="refresh_token"):
        zoho_credentials({**ZOHO_ENV, "ZOHO_REFRESH_TOKEN": ""})


def test_zoho_config_dir_defaults_to_the_sign_project():
    from src.entrypoints.secrets import zoho_config_dir

    assert zoho_config_dir({}) == Path("~/.config/zoho-sign").expanduser()
    assert zoho_config_dir({"ZOHO_SIGN_CONFIG_DIR": "/srv/sign"}) == Path("/srv/sign")


def test_settings_carry_the_annexes_of_each_property():
    from src.conf import info_apis as ids

    settings = Settings.from_environment(SECRETS)
    assert set(settings.property_annexes) == set(ids.MAP_PAGE_NOTION_BIEN_TO_REPO)
    assert all(ids.NOTICE_INFORMATION_ID in annexes for annexes in settings.property_annexes.values())


class TestCliOptions:
    def parse(self, *argv):
        from src.entrypoints.cli import parse_args

        return parse_args(list(argv))

    def test_signature_modes(self):
        args = self.parse("--signature", "--dry-run")
        assert args.signature and args.dry_run and not args.envoi_test
        assert self.parse("--signature", "--envoi-test").envoi_test
        assert not self.parse().signature

    @pytest.mark.parametrize("argv", [["--dry-run"], ["--envoi-test"], ["--signature", "--envoi-seulement"]])
    def test_incompatible_options_are_refused(self, argv):
        with pytest.raises(SystemExit):
            self.parse(*argv)
