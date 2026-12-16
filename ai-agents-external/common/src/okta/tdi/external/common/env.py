import os
from typing import Any, Callable

from okta.tdi.external.common.aws.secrets import get_secret_json
from okta.tdi.external.common.aws.ssm import ssm_iterator
from okta.tdi.external.common.utils import logger, not_none

log = logger(__name__)


class EnvConfig:
    """
    Base class for various environment configs to encapsulate runtime modules from multiple sources of env settings.
    Runtime components will rely on single env access point - Env (see below) which in turn will utilize different
    EnvConfig implementations to resolve the variables, which may come from different sources
    e.g. dynamic calls, CLI, OS env vars, config files, AWS SSM, DB, etc.

    If a new source is needed, implement corresponding EnvConfig subclass (in some cases simply wrap existing utilities)
    and add it to the chain of configs in Env, without changing the runtime components code.
    """

    def __init__(self, name: str, attributes_map: dict[str, Any], default_config: 'EnvConfig | None' = None):
        self._name = name
        self._attributes_map = attributes_map
        self._default_config = default_config

    def _resolve_var(self, var: str) -> Any:
        """
        Subclasses must implement this method to resolve env variables to values.
        Depending on the implementation subclasses may or may not cache the resolved values.
        """
        return None

    def __getattr__(self, attr: str) -> Any:
        """
        In many cases attribute name within Python code does not match the name of the variable in the config source,
        the attributes_map defines the mapping between them, and this method resolves the config variable name first,
        which can be dynamic (e.g. a lambda function to call secrets manager) or static, and then resolves the variable value.
        """
        var = self._attributes_map.get(attr)
        if isinstance(var, Callable):
            var = var()
            self._attributes_map[attr] = var
        if var is None:
            return None if self._default_config is None else getattr(self._default_config, attr)
        res = self._resolve_var(var)
        return res if res is not None or self._default_config is None else getattr(self._default_config, attr)

    def print_values(self):
        log.info(f"{self._name} config:")
        for attr, var in self._attributes_map.items():
            var_info = "__lazy__" if isinstance(var, Callable) else var
            val_info = "__lazy__" if isinstance(var, Callable) else self._resolve_var(var)
            attr_lower = attr.lower()
            val_print = "__masked__" if any([it in attr_lower for it in ["password", "secret", "token", "api_key"]]) else val_info
            if var_info == val_info:
                log.info(f"    {attr}: {val_print}")
            else:
                log.info(f"    {attr} ({var_info}): {val_print}")
        if self._default_config is not None:
            self._default_config.print_values()


class OSEnvConfig(EnvConfig):
    """
    EnvConfig implementation that resolves variables from OS environment variables.
    Example:
        OSEnvConfig(
            attributes_map={
                "db_host": "DB_HOST",
                "db_port": "DB_PORT",
                "db_user": "DB_USER",
                "db_password": lambda: get_secrets_manager().get_db_credentials()["password"]
            }
        )
        ...
        Env.current().db_host -> will resolve to the value of DB_HOST env variable
    """

    def __init__(self, attributes_map: dict[str, Any], default_config: EnvConfig | None = None, name: str = "OS"):
        super().__init__(name, attributes_map, default_config)

    def _resolve_var(self, var: str) -> Any:
        return os.getenv(var)


class DictEnvConfig(EnvConfig):
    """
    EnvConfig implementation that resolves variables from a provided dictionary.
    Example:
        DictEnvConfig(
            attributes_map={
                "db_host": "xyz",
                "db_port": 123
            }
        )
    ...
    Env.current().db_host -> will resolve to the mapped "xyz" value
    """

    def __init__(self, attributes_map: dict[str, Any], default_config: EnvConfig | None = None, name: str = "Dictionary"):
        super().__init__(name, attributes_map, default_config)

    def _resolve_var(self, var: Any) -> Any:
        """
        In this case the var is the value itself.
        """
        return var


class SSMEnvConfig(EnvConfig):
    """
    EnvConfig implementation that resolves variables from AWS SSM Parameter Store.
    Example:
        SSMEnvConfig(
            prefix="/MyApp",
            attributes_map={
                "db_host": "DBHost",
                "db_port": "DBPort"
            }
        )
    ...
    Env.current().db_host -> will resolve to the value of /MyApp/DBHost parameter in SSM Parameter Store
    """

    def __init__(self, prefix: str, attributes_map: dict[str, Any], default_config: EnvConfig | None = None, name: str = "SSM"):
        super().__init__(name, attributes_map, default_config)
        path = prefix if prefix.startswith("/") else f"/{prefix}"
        self.__ssm_values = {key: val for key, val in ssm_iterator(path, is_recursive=False)}

    def _resolve_var(self, var: str) -> Any:
        return self.__ssm_values.get(var)


class SecretsEnvConfig(EnvConfig):
    """
    EnvConfig implementation that resolves variables from a single AWS Secrets Manager JSON secret.
    The secret must be a flat JSON object; keys in attributes_map map Python attribute names to JSON field names.
    secret_id accepts either a secret name or full ARN.
    Example:
        SecretsEnvConfig(
            secret_id="my-app/app-config",
            attributes_map={"cache_uri": "CACHE_URI"}
        )
        Env.current().cache_uri -> value of the "CACHE_URI" key in the secret JSON
    """

    def __init__(self, secret_id: str, attributes_map: dict[str, Any], default_config: EnvConfig | None = None, name: str = "SecretsManager"):
        super().__init__(name, attributes_map, default_config)
        try:
            self.__values = get_secret_json(secret_id) or {}
        except Exception as e:
            log.warning(f"SecretsEnvConfig: failed to load secret {secret_id}: {e}")
            self.__values = {}

    def _resolve_var(self, var: str) -> Any:
        return self.__values.get(var)

    def print_values(self):
        # forcing this config to unconditionally mask all the values
        log.info(f"{self._name} config:")
        for attr, var in self._attributes_map.items():
            log.info(f"    {attr} ({var}): __masked__")
        if self._default_config is not None:
            self._default_config.print_values()


class Env:

    __singleton = None

    def __init__(self, config: EnvConfig):
        self.__config = config

    def __getattr__(self, attr: str) -> Any:
        return getattr(self.__config, attr)

    def print(self):
        self.__config.print_values()

    @staticmethod
    def current() -> 'Env':
        return Env.__singleton

    @staticmethod
    def set_current(default_env: dict[str, Any] | None = None,
                    dict_env: dict[str, Any] | None = None,
                    os_env: dict[str, Any] | None = None,
                    ssm_env: dict[str, Any] | None = None,
                    secrets_env: dict[str, Any] | None = None):
        """
        This method defines the order of precedence for env configs:
        1. Secrets Manager config - has the highest precedence
        2. SSM config
        3. OS env config
        4. Dict config
        5. Default config - the lowest precedence
        """
        config = None
        if default_env is not None:
            config = DictEnvConfig(name="Defaults", attributes_map=default_env)
        if dict_env is not None:
            config = DictEnvConfig(attributes_map=dict_env, default_config=config)
        if os_env is not None:
            config = OSEnvConfig(attributes_map=os_env, default_config=config)
        if ssm_env is not None:
            config = SSMEnvConfig(
                prefix=not_none(ssm_env.get("prefix"), "SSM env config is missing prefix key"),
                attributes_map=ssm_env.get("parameters", {}),
                default_config=config
            )
        if secrets_env is not None:
            config = SecretsEnvConfig(
                secret_id=not_none(secrets_env.get("secrets_name"), "Secrets Manager env config is missing secret_arn key"),
                attributes_map=secrets_env.get("parameters", {}),
                default_config=config
            )
        if config is None:
            config = EnvConfig(name="Empty", attributes_map={})
        Env.__singleton = Env(config)
