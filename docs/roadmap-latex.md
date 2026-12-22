# Roadmap LaTeX — v0.2.0

Support LaTeX avec un niveau de customisation comparable à ltex-ls.

## Analyse de l'existant

### ltex-ls (référence)

**711 signatures de commandes** par défaut + **~15 environnements** + environnements babel.

**3 actions** par commande/environnement :

| Action | Commande | Environnement |
|--------|----------|---------------|
| `Default` | Nom ignoré, arguments conservés | Arguments ignorés, contenu conservé |
| `Ignore` | Commande + arguments ignorés | Tout ignoré (args + contenu) |
| `Dummy` | Remplacé par un dummy word (`Jimmy-N`) | — |

**Format des prototypes de commandes** : `\cite{}`, `\cite[]{}`, `\cite[][] {}`, `\Autocites()()[][]{}()`
- `{}` = argument obligatoire entre accolades
- `[]` = argument optionnel entre crochets
- `()` = argument entre parenthèses

**Commandes par défaut notable** :
- `\cite`, `\ref`, `\label`, `\pageref`, `\eqref` → `Dummy` (références = mots dans la phrase)
- `\documentclass`, `\usepackage`, `\includegraphics` → `Ignore`
- `\textbf`, `\textit`, `\emph` → `Default` (le contenu est du texte à vérifier)
- `\url`, `\href{}{}` → `Ignore` (URLs)
- `\item` → `Default` (marqueur de liste)

**Environnements par défaut en `Ignore`** :
`verbatim`, `lstlisting`, `minted`, `tikzpicture`, `textpos`, `frame` (beamer), langues babel

**Environnements math** (détectés automatiquement) :
`math`, `displaymath`, `equation`, `equation*`, `align`, `align*`, `gather`, `multline`, `eqnarray`, `$$...$$`, `\[...\]`, `\(...\)`

### latex-workshop

Ne fait pas de correction grammaticale lui-même. Délègue à ltex/ltex-plus.
La customisation se fait via les settings ltex (`ltex.latex.commands`, `ltex.latex.environments`).

---

## Roadmap d'implémentation

### Phase 1 — Parser LaTeX de base (v0.2.0)

- [ ] **Détection des commentaires** `%...` → IGNORE
- [ ] **Détection des environnements** `\begin{env}...\end{env}`
  - Parser avec nesting (environnements imbriqués)
  - Liste par défaut : `verbatim`, `lstlisting`, `minted`, `tikzpicture`, `equation`, `align`, `gather`, `multline`, `eqnarray`, `displaymath`, `math`
- [ ] **Détection des commandes** `\commande{arg}[opt]`
  - Parser les arguments `{...}`, `[...]`, `(...)`
  - Gestion des accolades imbriquées
- [ ] **Détection du math inline** `$...$`, `\(...\)` → DUMMY
- [ ] **Détection du math display** `$$...$$`, `\[...\]` → IGNORE

### Phase 2 — Système de signatures (v0.2.0)

- [ ] **Format de prototype** : `\cite{}`, `\cite[]{}`, `\href{}{}`
  - Parser le prototype en regex
  - Support `{}`, `[]`, `()` comme types d'arguments
  - Support `*` (variante étoilée : `\cite*{}`)
- [ ] **3 actions** : `default`, `ignore`, `dummy`
  - `default` : nom blanki, arguments conservés
  - `ignore` : tout blanki (commande + args)
  - `dummy` : remplacé par `Jimmy-N` paddé
- [ ] **Liste par défaut** (~50 commandes courantes, sous-ensemble des 711 ltex-ls)
  - Références : `\cite`, `\ref`, `\label`, `\pageref`, `\eqref`, `\autoref`, `\cref`, `\Cref`
  - Structure : `\section`, `\subsection`, `\subsubsection`, `\paragraph`, `\chapter`, `\part`
  - Formatage : `\textbf`, `\textit`, `\emph`, `\texttt`, `\underline`, `\textsc`
  - Listes : `\item`, `\begin{itemize}`, `\begin{enumerate}`, `\begin{description}`
  - Images/figures : `\includegraphics`, `\caption`, `\label`, `\begin{figure}`, `\begin{table}`, `\begin{tabular}`
  - URLs : `\url`, `\href`, `\urlstyle`
  - Document : `\documentclass`, `\usepackage`, `\title`, `\author`, `\date`, `\maketitle`, `\tableofcontents`
  - Math : `\frac`, `\sqrt`, `\sum`, `\int`, `\alpha`-`\omega`, `\mathbb`, `\mathcal`, `\mathbf`
  - Divers : `\footnote`, `\marginpar`, `\newline`, `\\`, `\noindent`, `\indent`

### Phase 3 — Configuration utilisateur (v0.2.0)

- [ ] **Settings `latexCommands`** dans settings.json :
  ```json
  {
    "grammalecte": {
      "latexCommands": {
        "\\cite{}": "dummy",
        "\\mycommand{}": "ignore",
        "\\textbf{}": "default"
      }
    }
  }
  ```
- [ ] **Settings `latexEnvironments`** :
  ```json
  {
    "grammalecte": {
      "latexEnvironments": {
        "lstlisting": "ignore",
        "mycustomenv": "ignore",
        "quote": "default"
      }
    }
  }
  ```
- [ ] **Merge** : config utilisateur écrase les défauts (pattern ltex-ls)
- [ ] **Persistance** : quick fix "Toujours ignorer \commande" → external file

### Phase 4 — Quick fixes LaTeX (v0.2.1)

- [ ] **« Ignorer \commande »** sur un faux positif → ajoute à `latexCommands` en `ignore`
- [ ] **« Ignorer l'environnement »** → ajoute à `latexEnvironments` en `ignore`
- [ ] **« Remplacer par dummy »** → ajoute en `dummy`
- [ ] Persistance via `~/.config/grammalecte/latex_commands.txt` et `latex_environments.txt`

### Phase 5 — Finitions (v0.2.x)

- [ ] **Support babel** : détection `\begin{otherlanguage}{english}` → change la langue
- [ ] **Support beamer** : `\begin{frame}`, `\frametitle`, `\begin{block}`
- [ ] **Support tikz** : `\begin{tikzpicture}` → IGNORE par défaut
- [ ] **Support minted/listings** : options de configuration du package
- [ ] **Détection du mode math dans le texte** : `\(`, `\)`, `$` escapés `\$`
- [ ] **Tests** : suite de tests sur des documents LaTeX réels

---

## Structure technique

```
server/grammalecte_lsp/scraping/
├── base.py          # Existant : BaseScraper, DummyGenerator, CellSegment
├── markdown.py      # Existant : MarkdownScraper
├── latex.py         # NOUVEAU : LatexScraper
│   ├── LatexScraper
│   ├── CommandSignature (parse \cite[]{} → regex)
│   ├── EnvironmentSignature
│   └── DEFAULT_COMMANDS / DEFAULT_ENVIRONMENTS
└── __init__.py      # Export LatexScraper
```

## Configuration settings.json (cible)

```json
{
  "lsp": {
    "grammalecte-lsp": {
      "settings": {
        "grammalecte": {
          "latexCommands": {
            "\\cite{}": "dummy",
            "\\cite[]{}": "dummy",
            "\\myref{}": "ignore",
            "\\textbf{}": "default"
          },
          "latexEnvironments": {
            "lstlisting": "ignore",
            "verbatim": "ignore",
            "minted": "ignore",
            "tikzpicture": "ignore",
            "mycustomenv": "ignore"
          }
        }
      }
    }
  }
}
```

## Fichiers externes (persistance quick fixes)

```
~/.config/grammalecte/
├── dictionary.txt          # Existant
├── disabled_rules.txt      # Existant
├── latex_commands.txt      # NOUVEAU : \cite{}=dummy
└── latex_environments.txt  # NOUVEAU : lstlisting=ignore
```

Format : `prototype=action` une par ligne, `#` pour commentaires.
