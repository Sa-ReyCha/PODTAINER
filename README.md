# Podtainer

> Terminal UI para gestionar Podman desde el teclado — sin escribir un solo comando.

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![Textual](https://img.shields.io/badge/Textual-8.2.7-blueviolet)
![Platform](https://img.shields.io/badge/Platform-macOS%20%2F%20Linux-lightgrey)

---

## ¿Qué es?

**Podtainer** es una TUI (Text User Interface) escrita en Python con [Textual](https://textual.textualize.io/) que expone todas las operaciones cotidianas de Podman en un panel interactivo navegable con el teclado. Sin flags, sin man pages, sin copiar IDs de containers.

---

## Capturas

```
┌─ Infra Manager — Podman TUI ──────────────────────────── 14:32:05 ─┐
│  Pods [1]  Volúmenes [2]  Containers [3]  Compose [4]  Stats [5]   │
├────────────────────────────────────────────────────────────────────┤
│  NAME          STATUS    CONTAINERS  INFRA ID                       │
│  web-stack     Running   3           a1b2c3d4e5f6                   │
│  ▶ db-pod      Degraded  2           f6e5d4c3b2a1                   │
├────────────────────────────────────────────────────────────────────┤
│  i inspect  s start  S stop  r restart  k kill  p pause  n new  d del │
└────────────────────────────────────────────────────────────────────┘
```

---

## Arquitectura

```mermaid
graph TD
    subgraph TUI["Textual TUI (app.py)"]
        APP[InfraManageApp]

        subgraph Screens
            PS[PodsScreen\nTab 1]
            VS[VolumesScreen\nTab 2]
            CS[ContainersScreen\nTab 3]
            COM[ComposeScreen\nTab 4]
            ST[StatsScreen\nTab 5]
        end

        subgraph Modals
            IM[InspectModal\nJSON / YAML]
            CF[ConfirmModal\nYes / No]
            LM[LogsModal\nauto-refresh 3s]
            CP[CreatePodModal]
            CV[CreateVolumeModal]
        end

        SB[StatusBar]
    end

    PC[PodmanClient\npodman.py]

    APP --> PS & VS & CS & COM & ST
    APP --> SB
    PS  --> IM & CF & CP
    VS  --> IM & CF & CV
    CS  --> IM & CF & LM
    COM --> IM & CF & LM
    ST  --> APP

    PC -->|subprocess| Podman[(podman CLI)]
    PS & VS & CS & COM & ST --> PC
```

### Capas

| Capa | Archivos | Responsabilidad |
|------|----------|-----------------|
| **Shell** | `podman.py` | Único lugar con `subprocess`. Convierte salidas JSON en dicts Python. |
| **Screens** | `screens/*.py` | Una por tab. Construyen la DataTable, disparan acciones y abren modales. |
| **Modals** | `modals/*.py` | Overlays reutilizables: inspección, confirmación, logs, creación. |
| **App** | `app.py` | Orquesta tabs, keybindings globales, auto-refresh cada 30 s. |
| **Estilos** | `app.tcss` | CSS de Textual, diseño responsive de la grilla. |

---

## Tabs y funciones

| Tecla | Tab | Funciones principales |
|-------|-----|-----------------------|
| `1` | **Pods** | inspect · start / stop / restart / kill / pause · nuevo · eliminar |
| `2` | **Volúmenes** | inspect · nuevo · eliminar · prune |
| `3` | **Containers** | logs (`Enter`) · start / stop / restart · eliminar · exec · filtrar |
| `4` | **Compose** | up / down · start / stop / restart · pull · logs · ver YAML |
| `5` | **Stats** | CPU% · mem uso · mem% · net I/O · block I/O · PIDs — auto 5 s |

---

## Requisitos

- Python 3.10+
- [Podman](https://podman.io/) instalado y con una máquina corriendo (`podman machine start`)
- `docker-compose` como backend de `podman compose` (en macOS: `brew install docker-compose`)

---

## Instalación

```bash
git clone https://github.com/santireycha/podtainer.git
cd podtainer
python -m venv .venv
source .venv/bin/activate      # Linux / macOS bash
# source .venv/bin/activate.fish  # fish shell
pip install -e .
```

---

## Cómo correr

```bash
# Activar el venv primero
source .venv/bin/activate.fish

python -m infra_manage
```

**Alias recomendado (fish):**

```fish
alias podtainer="~/ruta/al/proyecto/.venv/bin/python -m infra_manage"
```

**Atajos globales:**

| Tecla | Acción |
|-------|--------|
| `1`–`5` | Cambiar tab |
| `r` | Refresh manual del tab activo |
| `q` | Salir |

---

## Dependencias

```
textual>=8.2.7
```

---

## Licencia

MIT
