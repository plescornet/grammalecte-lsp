"""Tests for LaTeX quick fixes: context detection and persistence."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from grammalecte_lsp.scraping.latex import LatexScraper


def make_scraper(user_commands=None, user_envs=None):
    config = {}
    if user_commands:
        config["latexCommands"] = user_commands
    if user_envs:
        config["latexEnvironments"] = user_envs
    return LatexScraper(config=config)


class TestFindContextCommands:
    def test_unknown_command_simple_arg(self):
        scraper = make_scraper()
        text = "Voici \\ocaml{let x = 1} en ligne."
        ctx = scraper.find_context(text, text.index("let"))
        assert ctx.command_name == "ocaml"
        assert ctx.command_prototype == "\\ocaml{}"

    def test_unknown_command_optional_and_mandatory(self):
        scraper = make_scraper()
        text = "\\foo[opt]{bar} suite"
        ctx = scraper.find_context(text, text.index("bar"))
        assert ctx.command_name == "foo"
        assert ctx.command_prototype == "\\foo[]{}"

    def test_known_command_uses_signature(self):
        scraper = make_scraper()
        text = "du \\textbf{gras} ici"
        ctx = scraper.find_context(text, text.index("gras"))
        assert ctx.command_name == "textbf"
        assert ctx.command_prototype == "\\textbf{}"

    def test_innermost_command_wins(self):
        scraper = make_scraper()
        text = "\\textbf{\\ocaml{xyz}} fin"
        ctx = scraper.find_context(text, text.index("xyz"))
        assert ctx.command_name == "ocaml"
        assert ctx.command_prototype == "\\ocaml{}"

    def test_starred_command(self):
        scraper = make_scraper()
        text = "\\foo*{bar} suite"
        ctx = scraper.find_context(text, text.index("bar"))
        assert ctx.command_prototype == "\\foo*{}"

    def test_plain_text_no_context(self):
        scraper = make_scraper()
        ctx = scraper.find_context("juste du texte simple", 5)
        assert ctx.command_name is None
        assert ctx.command_prototype is None
        assert ctx.environment is None

    def test_inside_math_no_context(self):
        scraper = make_scraper()
        text = "calcul $x + y$ fini"
        ctx = scraper.find_context(text, text.index("x"))
        assert ctx.command_prototype is None

    def test_inside_comment_no_context(self):
        scraper = make_scraper()
        text = "texte % commentaire \\foo{bar}\nsuite"
        ctx = scraper.find_context(text, text.index("commentaire"))
        assert ctx.command_prototype is None

    def test_group_after_blank_line_not_captured(self):
        scraper = make_scraper()
        text = "\\foo\n\n{bar} suite"
        ctx = scraper.find_context(text, text.index("bar"))
        assert ctx.command_prototype is None

    def test_out_of_bounds_offset(self):
        scraper = make_scraper()
        ctx = scraper.find_context("\\foo{bar}", 100)
        assert ctx.command_prototype is None
        ctx = scraper.find_context("\\foo{bar}", -1)
        assert ctx.command_prototype is None


class TestFindContextEnvironments:
    def test_inside_environment(self):
        scraper = make_scraper()
        text = "\\begin{ocamlcode}\nlet x = 1\n\\end{ocamlcode}\naprès"
        ctx = scraper.find_context(text, text.index("let"))
        assert ctx.environment == "ocamlcode"

    def test_innermost_environment(self):
        scraper = make_scraper()
        text = "\\begin{outer}\n\\begin{inner}\nx\n\\end{inner}\n\\end{outer}\n"
        ctx = scraper.find_context(text, text.index("x"))
        assert ctx.environment == "inner"

    def test_outside_environment(self):
        scraper = make_scraper()
        text = "\\begin{env}\nx\n\\end{env}\ny"
        ctx = scraper.find_context(text, text.index("y"))
        assert ctx.environment is None

    def test_command_and_environment_together(self):
        scraper = make_scraper()
        text = "\\begin{env}\n\\foo{bar}\n\\end{env}\n"
        ctx = scraper.find_context(text, text.index("bar"))
        assert ctx.environment == "env"
        assert ctx.command_name == "foo"

    def test_unclosed_environment_spans_to_eof(self):
        scraper = make_scraper()
        text = "\\begin{env}\ndu texte"
        ctx = scraper.find_context(text, text.index("texte"))
        assert ctx.environment == "env"


class TestUpsertExternalFileEntry:
    def test_insert_replace_and_preserve_comments(self, tmp_path, monkeypatch):
        from grammalecte_lsp.server import server

        target = tmp_path / "latex_commands.txt"
        monkeypatch.setattr(server, "_get_external_files", lambda key: [str(target)])

        # Insert
        assert server._upsert_external_file_entry("latexCommands", "\\foo{}=ignore")
        assert target.read_text(encoding="utf-8") == "\\foo{}=ignore\n"

        # Replace same field (no duplicate)
        assert server._upsert_external_file_entry("latexCommands", "\\foo{}=dummy")
        assert target.read_text(encoding="utf-8") == "\\foo{}=dummy\n"

        # Different field appends
        assert server._upsert_external_file_entry("latexCommands", "\\bar{}=ignore")
        content = target.read_text(encoding="utf-8")
        assert "\\foo{}=dummy" in content
        assert "\\bar{}=ignore" in content

        # Comments preserved on replace
        target.write_text("# comment\n\\foo{}=ignore\n", encoding="utf-8")
        server._upsert_external_file_entry("latexCommands", "\\foo{}=dummy")
        assert target.read_text(encoding="utf-8") == "# comment\n\\foo{}=dummy\n"


class TestSetLatexCommand:
    def test_persists_updates_config_and_clears_cache(self, tmp_path, monkeypatch):
        from grammalecte_lsp.server import server

        target = tmp_path / "latex_commands.txt"
        monkeypatch.setattr(server, "_get_external_files", lambda key: [str(target)])
        monkeypatch.setattr(server, "_config", {"latexCommands": {}})
        monkeypatch.setattr(server, "_scrapers", {"latex": "sentinel"})
        monkeypatch.setattr(server, "_recheck_open_documents", lambda: None)

        server.set_latex_command("\\foo{}", "ignore")

        assert target.read_text(encoding="utf-8") == "\\foo{}=ignore\n"
        assert server._config["latexCommands"]["\\foo{}"] == "ignore"
        assert server._scrapers == {}

    def test_invalid_action_falls_back_to_default(self, tmp_path, monkeypatch):
        from grammalecte_lsp.server import server

        target = tmp_path / "latex_commands.txt"
        monkeypatch.setattr(server, "_get_external_files", lambda key: [str(target)])
        monkeypatch.setattr(server, "_config", {"latexCommands": {}})
        monkeypatch.setattr(server, "_scrapers", {})
        monkeypatch.setattr(server, "_recheck_open_documents", lambda: None)

        server.set_latex_command("\\foo{}", "bogus")
        assert server._config["latexCommands"]["\\foo{}"] == "default"


class TestSetLatexEnvironment:
    def test_persists_updates_config_and_clears_cache(self, tmp_path, monkeypatch):
        from grammalecte_lsp.server import server

        target = tmp_path / "latex_environments.txt"
        monkeypatch.setattr(server, "_get_external_files", lambda key: [str(target)])
        monkeypatch.setattr(server, "_config", {"latexEnvironments": {}})
        monkeypatch.setattr(server, "_scrapers", {"latex": "sentinel"})
        monkeypatch.setattr(server, "_recheck_open_documents", lambda: None)

        server.set_latex_environment("ocamlcode", "ignore")

        assert target.read_text(encoding="utf-8") == "ocamlcode=ignore\n"
        assert server._config["latexEnvironments"]["ocamlcode"] == "ignore"
        assert server._scrapers == {}
