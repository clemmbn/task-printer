# task-printer

A small Flask API that turns tasks into printed tickets on a USB thermal
receipt printer. POST a list of tasks, and each one is rendered as an image
(breadcrumb, title, priority, date, note) and printed via ESC/POS.

Built to run on a Raspberry Pi Zero 2W with a printer attached over USB, but
runs anywhere with Python 3.13+ and a compatible printer.

## How it works

- `src/task_printer/main.py` — Flask app exposing `/print-tasks` and
  `/health`. Connects to the printer lazily (on first print, not at
  startup) so the server still comes up if the printer is unplugged.
- `src/task_printer/task_ticket.py` — Renders a task dict into a 576px-wide
  ticket image using Pillow's `ImageDraw` directly (no browser/HTML
  renderer), which keeps memory usage low enough for a Pi Zero 2W. Bundles
  JetBrains Mono as the ticket font.
- If image rendering or printing fails for a task, it falls back to a
  plain-text ESC/POS print of the same content.

## Requirements

- Python 3.13+
- [uv](https://docs.astral.sh/uv/) for dependency management
- A USB ESC/POS-compatible thermal printer (default config targets an Epson
  TM-T20II)

## Setup

```bash
uv sync
```

### Printer configuration

The printer's USB vendor/product ID and ESC/POS profile are read from
environment variables, since they're specific to whichever printer is
plugged in:

| Variable                     | Default  | Description                                 |
| ----------------------------- | -------- | -------------------------------------------- |
| `TASK_PRINTER_USB_VENDOR_ID`  | `0x0483` | USB vendor ID (hex)                          |
| `TASK_PRINTER_USB_PRODUCT_ID` | `0x5743` | USB product ID (hex)                         |
| `TASK_PRINTER_PROFILE`       | `TM-T20II` | [python-escpos capability profile](https://python-escpos.readthedocs.io/en/latest/user/printer_profiles.html) name |

Find your printer's vendor/product IDs with `lsusb` (Linux) or
`system_profiler SPUSBDataType` (macOS).

On Linux/Raspberry Pi OS, add a `udev` rule so the printer is accessible
without root:

```bash
echo 'SUBSYSTEM=="usb", ATTR{idVendor}=="XXXX", ATTR{idProduct}=="XXXX", MODE="0666"' \
  | sudo tee /etc/udev/rules.d/99-task-printer.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
```

### Running

```bash
uv run task-printer
```

This starts the Flask server on `0.0.0.0:5000`. Set `FLASK_DEBUG=true` to
run with Flask's debug/reload mode enabled.

## API

### `POST /print-tasks`

Body: a JSON array of task objects.

| Field                | Type   | Required | Description                              |
| --------------------- | ------ | -------- | ----------------------------------------- |
| `title`               | string | yes      | Ticket title                              |
| `grand_grand_parent`  | string | no       | First breadcrumb segment                  |
| `grand_parent`        | string | no       | Second breadcrumb segment                 |
| `parent`              | string | no       | Third breadcrumb segment                  |
| `priority`            | int    | no       | Rendered as that many `!` marks           |
| `date`                | string | no       | Freeform date/time label                  |
| `note`                | string | no       | Extra note printed below a divider        |

Tasks missing a `title` are skipped and reported back by index. Each valid
task is printed as a separate ticket (image, cut after each).

```bash
curl -X POST http://localhost:5000/print-tasks \
  -H "Content-Type: application/json" \
  -d '[
    {
      "grand_grand_parent": "Clean the house",
      "grand_parent": "Kitchen",
      "parent": "Sink",
      "title": "Wash the dishes",
      "priority": 3,
      "date": "23 JUN 14:00",
      "note": "Make sure to dry every plate before putting in the drawer"
    }
  ]'
```

Response:

```json
{ "success": true, "message": "Successfully printed 1 tasks" }
```

If some tasks were skipped (missing `title`), the response also includes
`skipped_indices`.

### `GET /health`

Returns service status and whether the printer is currently reachable,
without printing anything:

```json
{ "status": "healthy", "service": "task-printer", "printer": "connected" }
```

## Previewing a ticket without a printer

`task_ticket.py` can be run directly to render a sample ticket to a PNG,
useful for iterating on layout without a physical printer attached:

```bash
uv run src/task_printer/task_ticket.py
# writes test_task_ticket.png
```

## Deploying to a Raspberry Pi

`sync.sh` rsyncs the project (excluding `.venv/`, caches, etc. — see
`.syncignore`) to a Pi reachable at `clemmbn@raspzero.local`:

```bash
./sync.sh
ssh clemmbn@raspzero.local "cd ~/Desktop/Printer/task-printer && uv sync"
ssh clemmbn@raspzero.local "cd ~/Desktop/Printer/task-printer && uv run task-printer"
```

## Project layout

```
src/task_printer/
├── main.py           # Flask app: /print-tasks, /health, printer connection
├── task_ticket.py     # Pillow-based ticket image renderer
└── fonts/JetBrainsMono/  # Bundled ticket font
```
