use zed_extension_api::{
    self as zed, settings::LspSettings, Command, LanguageServerId, Result, Worktree,
};

struct GrammalecteExtension;

impl GrammalecteExtension {
    /// Find the Python interpreter and the grammalecte-lsp server script.
    ///
    /// Priority:
    /// 1. Custom path from LSP settings (lsp.grammalecte-lsp.binary)
    /// 2. `grammalecte-lsp` in PATH (installed via pip)
    /// 3. Hardcoded fallback paths (Flatpak + system)
    /// 4. Python module: `python3 -m grammalecte_lsp.server`
    fn language_server_command(
        &mut self,
        language_server_id: &LanguageServerId,
        worktree: &Worktree,
    ) -> Result<Command> {
        let settings = LspSettings::for_worktree(language_server_id.as_ref(), worktree)?;

        // 1. Custom binary path from settings
        if let Some(binary) = settings.binary {
            if let Some(path) = binary.path {
                return Ok(Command {
                    command: path,
                    args: binary.arguments.unwrap_or_default(),
                    env: vec![],
                });
            }
        }

        // 2. Check if `grammalecte-lsp` is in PATH
        if let Some(path) = worktree.which("grammalecte-lsp") {
            return Ok(Command {
                command: path,
                args: vec![],
                env: vec![],
            });
        }

        // 3. Hardcoded fallback paths — worktree.which() may not find the
        // binary inside the Flatpak sandbox where PATH differs.
        let home = std::env::var("HOME").unwrap_or_else(|_| "/home/pierrels".into());
        let fallbacks = [
            format!("{}/.local/bin/grammalecte-lsp", home),
            format!("{}/.var/app/dev.zed.Zed/data/python/bin/grammalecte-lsp", home),
            "/usr/local/bin/grammalecte-lsp".into(),
            "/usr/bin/grammalecte-lsp".into(),
        ];
        for path in &fallbacks {
            if worktree.which(path) == Some(path.clone()) || std::path::Path::new(path).exists() {
                return Ok(Command {
                    command: path.clone(),
                    args: vec![],
                    env: vec![],
                });
            }
        }

        // 4. Fall back to `python3 -m grammalecte_lsp.server`
        let python = worktree
            .which("python3")
            .or_else(|| worktree.which("python"))
            .ok_or("Python 3 not found. Install Python 3.10+ and the grammalecte-lsp package.")?;

        Ok(Command {
            command: python,
            args: vec!["-m".into(), "grammalecte_lsp.server".into()],
            env: vec![],
        })
    }
}

impl zed::Extension for GrammalecteExtension {
    fn new() -> Self {
        Self
    }

    fn language_server_command(
        &mut self,
        language_server_id: &LanguageServerId,
        worktree: &Worktree,
    ) -> Result<Command> {
        self.language_server_command(language_server_id, worktree)
    }
}

zed::register_extension!(GrammalecteExtension);
