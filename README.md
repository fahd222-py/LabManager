# LabManager

**A desktop app for running a university robotics lab:** it tracks every robot, sensor, actuator, machine, hand tool and board, who has it, when it's due back, and how healthy it is.

Built with **Python, Tkinter and SQLite** as my project for *Introduction to AI with Python* at The American University in Cairo (supervised by Eng. Anas Emad).

![Dashboard](screenshots/1_dashboard.png)

## Features

- **104 assets in 6 categories**, each with its own health model: motors wear by hours used, sensors by days since calibration, hand tools by tip wear and corrosion
- **Interactive dashboard:** drill-down charts, category filtering, a health-threshold slider, and one-click returns for overdue items
- **Role-based access:** President, Vice President, team heads and students, each with different permissions and borrow limits
- **Secure logins:** passwords stored only as salted SHA-256 hashes
- **Persistent storage:** every change is saved instantly to a local SQLite database (`lab.db`)
- **Standalone Windows app:** packaged with PyInstaller, with a custom icon

![Assets page](screenshots/2_assets.png)

## OOP design

| Principle | Where it shows |
|---|---|
| Encapsulation | An asset's status, borrower and due date are private and change only through `borrow()`, `return_asset()` and `send_to_maintenance()` |
| Abstraction | `Asset` and `User` are abstract base classes; the GUI talks only to `LabManager`, and only `Database` contains SQL |
| Inheritance | `Robot`, `Sensor`, `Actuator`, `Machine`, `Tool`, `Electronics` extend `Asset`; `VicePresident` extends `President` |
| Polymorphism | `asset.health()` is computed differently for every asset type; each role defines its own `borrow_limit()` and `can_lend_to()` |

## Run it

Requires Python 3.10+ (Tkinter and SQLite come with Python).

```
python lab_manager.py
```

On the first run the app creates `lab.db` with sample data. Delete `lab.db` to reset it.

## Build the .exe

```
pip install pyinstaller
pyinstaller --onefile --windowed --name "LabManager" --icon app.ico --add-data "app.ico;." lab_manager.py
```

The app appears in `dist/LabManager.exe`.

## Files

| File | Purpose |
|---|---|
| `lab_manager.py` | The whole application |
| `app.ico` | App icon |
| `LabManager_Technical_Report.pdf` | Technical report |
| `screenshots/` | Images used in this README |
