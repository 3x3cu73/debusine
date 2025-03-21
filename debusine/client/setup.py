# Copyright © The Debusine Developers
# See the AUTHORS file at the top-level directory of this distribution
#
# This file is part of Debusine. It is subject to the license terms
# in the LICENSE file found in the top-level directory of this
# distribution. No part of Debusine, including this file, may be copied,
# modified, propagated, or distributed except according to the terms
# contained in the LICENSE file.

"""debusine-client guided setup interface."""

import json
import os
import platform
import re
import secrets
import urllib.parse
from pathlib import Path
from typing import Any, assert_never

import configobj
import requests
import rich.box
from configobj import ConfigObj
from rich.console import Console
from rich.prompt import Confirm
from rich.table import Table
from xkcdpass import xkcd_password

from debusine.client.config import ConfigHandler
from debusine.client.dataentry import DataEntry
from debusine.client.models import (
    EnrollConfirmPayload,
    EnrollOutcome,
    EnrollPayload,
)


class ServerConfig:
    """Server configuration editor backend."""

    #: Server name identifying the configuration section to edit
    server_name: str
    #: Default scope
    scope: str
    #: API URL
    api_url: str
    #: API token
    api_token: str | None

    def __init__(self, config: ConfigObj, server: str) -> None:
        """
        Create a ServerConfig.

        :param config: configuration file
        :param server: server name or URL
        """
        self.config = config
        # Load defaults from the provided server name
        self.set_server(server)

        xkcd_wordfile = xkcd_password.locate_wordfile()
        self.xkcd_words = xkcd_password.generate_wordlist(
            wordfile=xkcd_wordfile, min_length=5, max_length=8
        )

    def save(self) -> None:
        """Save the configuration."""
        path = Path(self.config.filename)
        path.parent.mkdir(parents=True, exist_ok=True)
        section = self.server_section
        section["api-url"] = self.api_url
        section["scope"] = self.scope
        if self.api_token is None:
            if "token" in section:
                del section["token"]
        else:
            section["token"] = self.api_token
        self.config.write()

    @property
    def server_section(self) -> configobj.Section:
        """Return the ConfigObj section we are editing."""
        key = f"server:{self.server_name}"
        if (section := self.config.get(key)) is None:
            self.config[key] = {}
            section = self.config[key]
        return section

    def set_server(self, server_name: str) -> None:
        """
        Set server name and URL.

        :param name: hostname or URL for the server.
        """
        if ":" not in server_name:
            # plain hostname
            server_url_parsed = urllib.parse.ParseResult(
                scheme="",
                netloc=server_name,
                path="",
                params="",
                query="",
                fragment="",
            )
            self.server_name = server_name
        elif re.match(r"^[^/]*:\d+(?:/|$)", server_name):
            # hostname:port, or just :port
            server_url_parsed = urllib.parse.ParseResult(
                scheme="",
                netloc=(
                    f"localhost{server_name}"
                    if server_name.startswith(":")
                    else server_name
                ),
                path="",
                params="",
                query="",
                fragment="",
            )
            assert server_url_parsed.hostname
            self.server_name = server_url_parsed.hostname
        else:
            # URL
            server_url_parsed = urllib.parse.urlparse(server_name)
            assert server_url_parsed.hostname
            self.server_name = server_url_parsed.hostname

        if not server_url_parsed.scheme:
            server_url_parsed = server_url_parsed._replace(
                scheme=(
                    "http"
                    if server_url_parsed.hostname == "localhost"
                    else "https"
                )
            )

        if os.path.basename(server_url_parsed.path.rstrip("/")) != "api":
            api_url_parsed = server_url_parsed._replace(
                path=os.path.join(server_url_parsed.path, "api")
            )
        else:
            api_url_parsed = server_url_parsed
        self.api_url = urllib.parse.urlunparse(api_url_parsed)
        if not self.api_url.endswith("/"):
            self.api_url += "/"

        # Override detected value with existing values found in config
        server_section = self.server_section
        if api_url := server_section.get("api-url"):
            self.api_url = api_url
        self.scope = server_section.get("scope", "debian")
        self.api_token = server_section.get("token")

    def lint(self) -> list[str]:
        """
        Run consistency checks on the current draft configuration.

        :returns: a list of messages, or empty if everything looks ordinary
        """
        res: list[str] = []

        api_url_parsed = urllib.parse.urlparse(self.api_url)

        if api_url_parsed.hostname == "localhost":
            expected_scheme = "http"
        else:
            expected_scheme = "https"

        if api_url_parsed.scheme != expected_scheme:
            res.append(
                f"Server url is an [bold]{api_url_parsed.scheme}[/] url,"
                f" should it be [bold]{expected_scheme}[/]?"
            )

        if not self.api_url.endswith("/api/"):
            res.append("API URL does not end in /api/")

        return res

    def fetch_token(self, console: Console) -> bool:
        """Get an API token from the server."""
        payload = EnrollPayload(
            # Nonce used to identify the enrolling session
            nonce=secrets.token_urlsafe(16),
            # Challenge text
            challenge=xkcd_password.generate_xkcdpassword(self.xkcd_words),
            scope=self.scope,
            hostname=platform.node(),
        )

        api_url_parsed = urllib.parse.urlparse(self.api_url)

        # URL used to get the token
        enroll_url_parsed = api_url_parsed._replace(
            path=os.path.join(api_url_parsed.path, "enroll/")
        )
        enroll_url = urllib.parse.urlunparse(enroll_url_parsed)

        # URL used for the user to confirm enrollment
        confirm_url_parsed = api_url_parsed._replace(
            path=os.path.normpath(
                os.path.join(
                    api_url_parsed.path, f"../-/enroll/confirm/{payload.nonce}/"
                )
            )
        )
        confirm_url = urllib.parse.urlunparse(confirm_url_parsed)

        console.print(
            ":point_right:",
            "Please visit",
            f"[link={confirm_url}]{rich.markup.escape(confirm_url)}[/]",
            "to confirm registration",
        )
        console.print(
            ":point_right:",
            "Make sure the page mentions the passphrase:"
            f' "[bold]{payload.challenge}[/]"',
        )

        payload_dict = payload.dict()
        try:
            response = requests.post(enroll_url, json=payload_dict)
        except Exception as e:
            console.print(":exclamation_mark:", "request to server failed:", e)
            return False

        if response.status_code != 200:
            console.print(
                ":exclamation_mark:",
                "The server returned status code",
                response.status_code,
            )
            try:
                result = response.json()
            except requests.exceptions.JSONDecodeError:
                console.print(
                    ":exclamation_mark:", rich.markup.escape(response.text)
                )
                return False
            else:
                if message := result.get("title"):
                    console.print(
                        ":exclamation_mark:", rich.markup.escape(message)
                    )
                else:
                    console.print(":exclamation_mark:", json.dumps(result))
            return False

        try:
            result = response.json()
        except requests.exceptions.JSONDecodeError:
            console.print(":exclamation_mark: Invalid JSON in response")
            return False

        try:
            confirmation = EnrollConfirmPayload.parse_obj(result)
        except ValueError:
            console.print(":exclamation_mark: Invalid response payload")
            return False

        match confirmation.outcome:
            case EnrollOutcome.CONFIRM:
                self.api_token = confirmation.token
                console.print(
                    ":white_check_mark: Confirmation confirmed, token acquired"
                )
            case EnrollOutcome.CANCEL:
                self.api_token = None
                console.print(":exclamation_mark: Confirmation cancelled")
            case _ as unreachable:
                assert_never(unreachable)

        return True


class ServerConfigEditor(DataEntry):
    """Interactive editor for ServerConfig."""

    prompt = "> "

    config: ServerConfig

    def __init__(
        self,
        config: ServerConfig,
        console: Console | None = None,
    ) -> None:
        """Initialize the ServerConfig editor."""
        super().__init__(console=console)
        self.config = config

    def lint_message(self, message: str) -> None:
        """Print a linter message."""
        self.console.print(f":point_right: {message}", highlight=False)

    def menu(self) -> None:
        """Print a menu for the user."""
        table = Table(box=rich.box.SIMPLE)
        table.add_column(
            f"Configuration for {self.config.server_name}",
            justify="left",
            no_wrap=True,
        )
        table.add_column("", justify="left", no_wrap=True)

        table.add_row(fr"\[server:[bold]{self.config.server_name}[bold]]", "")
        table.add_row(
            f"scope = [bold]{self.config.scope}[bold]", "([bold]sc[/]ope)"
        )
        table.add_row(
            f"api-url = [bold]{self.config.api_url}[bold]", "([bold]u[/]rl)"
        )
        table.add_row(
            "token = [italic]"
            + (
                "acquired on save"
                if self.config.api_token is None
                else "present"
            )
            + "[/]",
            "([bold]t[/]oken)",
        )

        self.console.print(table)

        for msg in self.config.lint():
            self.lint_message(msg)
        self.console.print()
        self.console.print(
            "Commands: [bold]u[/]rl, [bold]t[/]oken,"
            " [bold]sc[/]ope, [bold]s[/]ave, [bold]q[/]uit:"
        )

    def do_scope(self, arg: str) -> None:  # noqa: U100
        """Change the scope."""
        self.config.scope = self.input_line(
            "Enter scope", initial=self.config.scope, required=True
        )

    def do_url(self, arg: str) -> None:  # noqa: U100
        """Change the API URL."""
        self.config.api_url = self.input_line(
            "Enter API URL", initial=self.config.api_url, required=True
        )

    def do_token(self, arg: str) -> None:  # noqa: U100
        """Change the token."""
        self.config.api_token = (
            self.input_line(
                "Enter (or clear) API token", initial=self.config.api_token
            )
            or None
        )

    def do_quit(self, arg: str) -> bool:  # noqa: U100
        """Quit editor."""
        self.console.print(
            ":hand_with_fingers_splayed: Configuration left unchanged"
        )
        return super().do_quit(arg)

    def do_save(self, arg: str) -> bool:  # noqa: U100
        """Save the new configuration."""
        if not self.config.api_token:
            while True:
                if self.config.fetch_token(self.console):
                    break
                retry = Confirm.ask(
                    "Fetch failed: retry?", console=self.console
                )
                if not retry:
                    break

        self.config.save()
        self.console.print(":thumbs_up: Configuration saved")
        return True


class ServerSelector(DataEntry):
    """Interactive server selector."""

    prompt = "> "

    entries: list[str]
    selected: str | None

    def __init__(
        self, entries: list[str], console: Console | None = None
    ) -> None:
        """Initialize the Server selector."""
        super().__init__(console=console)
        self.entries = entries
        self.selected = None

    def menu(self) -> None:
        """Show a list of entries to pick from."""
        table = Table(title="Configured servers", box=rich.box.SIMPLE)
        table.add_column("#", justify="right", no_wrap=True)
        table.add_column("Name", justify="left", no_wrap=True)

        for idx, name in enumerate(self.entries, start=1):
            table.add_row(str(idx), name)

        self.console.print(table)

        self.console.print()

        if self.entries:
            if len(self.entries) == 1:
                numbers = "[bold]1[/], "
            else:
                numbers = f"[bold]1…{len(self.entries)}[/], "
        else:
            numbers = ""

        self.console.print(
            f"{numbers}[bold]n[/]ew, [bold]q[/]uit:", highlight=False
        )

    def do_new(self, arg: str) -> bool:  # noqa: U100
        """Create a new entry."""
        entry = self.input_line("New server name or URL")
        if not entry:
            return False
        else:
            self.selected = entry
            return True

    # Cmd.default is really expected to return a bool|None, and it looks like
    # badly typed (see how Cmd.onecmd uses it)
    def default(self, line: str) -> bool:  # type: ignore[override]
        """Handle entry IDs."""
        line = line.strip()
        if not re.match("^[0-9]+$", line):
            return super().default(line)

        value = int(line)
        if value < 1 or value > len(self.entries):
            self.console.print(
                "[red]Entry number must be between 1 and"
                f" {len(self.entries)}[/]"
            )
            return False

        self.selected = self.entries[value - 1]
        return True

    def cmdloop(self, intro: Any | None = None) -> None:
        """Run data entry."""
        if not self.entries:
            self.do_new("")
        else:
            super().cmdloop(intro=intro)


def setup_server(
    config_file_path: (
        str | os.PathLike[str]
    ) = ConfigHandler.DEFAULT_CONFIG_FILE_PATH,
    server: str | None = None,
    scope: str | None = None,
    console: Console | None = None,
) -> None:
    """Create or edit a server entry."""
    config_path = Path(config_file_path)
    config = ConfigObj(
        config_path.as_posix(),
        interpolation=False,
        list_values=False,
    )

    if server is None:
        # Ask the user to pick a server
        servers = [k[7:] for k in config.keys() if k.startswith("server:")]
        server_selector = ServerSelector(servers, console=console)
        server_selector.cmdloop()
        server = server_selector.selected

    if server is None:
        # Abort if no server was selected
        return

    server_config = ServerConfig(config, server)
    if scope is not None:
        server_config.scope = scope

    server_config_editor = ServerConfigEditor(server_config, console=console)
    server_config_editor.cmdloop()
