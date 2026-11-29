import hashlib
import json
import math
import os
import random
import sqlite3
import sys
import time
import tkinter as tk
import tkinter.font as tkfont
from abc import ABC, abstractmethod
from datetime import date, datetime, timedelta


BG = "#0A0F1E"          
SIDEBAR = "#070B17"
PANEL = "#0E1529"       
CARD = "#111A30"
CARD_ALT = "#172241"    
CARD_HI = "#1E2A52"     
INPUT = "#0B1226"
TRACK = "#1C2744"       
BORDER = "#1F2A48"
BORDER_HI = "#344170"
TEXT = "#EEF2FF"
MUTED = "#8F9ABD"
SUBTLE = "#5E6A92"
ACCENT = "#7C6CFF"
ACCENT_2 = "#4F7BFF"    
CYAN = "#22D3EE"
GOOD = "#22C55E"
WARN = "#F5A524"
BAD = "#F43F5E"
INFO = "#38BDF8"

CAT_COLORS = {
    "Robot": "#7C6CFF", "Sensor": "#22D3EE", "Actuator": "#F472B6",
    "Machine": "#F5A524", "Tool": "#A3E635", "Electronics": "#C084FC",
}
STATUS_COLORS = {"Available": GOOD, "Borrowed": INFO, "Overdue": BAD, "Maintenance": WARN}
AVATAR_COLORS = ["#7C6CFF", "#22D3EE", "#F472B6", "#F5A524", "#22C55E", "#38BDF8", "#C084FC", "#FB7185"]

 
class Asset(ABC):

    PREFIX = "AST"
 
    FIELDS = []

    def __init__(self, asset_id, name, location, cost):
        self._asset_id = asset_id
        self._name = name
        self._location = location
        self._cost = float(cost)
        self.__status = "Available"
        self.__borrower = None
        self.__due_date = None
        for attr, _label, _kind, default in self.FIELDS:
            setattr(self, attr, default)

    @property
    def asset_id(self): return self._asset_id
    @property
    def name(self): return self._name
    @property
    def location(self): return self._location
    @property
    def cost(self): return self._cost
    @property
    def status(self): return self.__status
    @property
    def borrower(self): return self.__borrower
    @property
    def due_date(self): return self.__due_date

    @property
    def is_overdue(self):
        return self.__status == "Borrowed" and self.__due_date < date.today()

    @property
    def display_status(self):
        return "Overdue" if self.is_overdue else self.__status

    def borrow(self, borrower, due_date):
        if self.__status != "Available":
            raise ValueError(f"'{self._name}' is not available (it is {self.__status.lower()}).")
        if self.health() < 15:
            raise ValueError(f"'{self._name}' is in critical condition and must be serviced first.")
        self.__status, self.__borrower, self.__due_date = "Borrowed", borrower, due_date

    def return_asset(self):
        if self.__status != "Borrowed":
            raise ValueError(f"'{self._name}' is not currently borrowed.")
        self.__status, self.__borrower, self.__due_date = "Available", None, None

    def send_to_maintenance(self):
        if self.__status == "Borrowed":
            raise ValueError(f"'{self._name}' must be returned before maintenance.")
        self.__status = "Maintenance"

    def finish_maintenance(self):
        if self.__status != "Maintenance":
            raise ValueError(f"'{self._name}' is not in maintenance.")
        self.service()
        self.__status = "Available"

    @abstractmethod
    def category(self): ...

    @abstractmethod
    def health(self):
        pass

    @abstractmethod
    def health_reason(self):
        pass

    @abstractmethod
    def service(self):
        pass

    def health_label(self):
        h = self.health()
        return "Good" if h >= 70 else "Fair" if h >= 40 else "Poor" if h >= 15 else "Critical"

    def extra_fields(self):
        return {label: getattr(self, attr) for attr, label, _k, _d in self.FIELDS}

    def set_extras(self, values):
        for attr, _label, kind, _d in self.FIELDS:
            if attr in values:
                v = values[attr]
                setattr(self, attr, v if isinstance(kind, list) else kind(v))

    def extras_dict(self):
        return {attr: getattr(self, attr) for attr, _l, _k, _d in self.FIELDS}

    def to_record(self):
        return (self._asset_id, self.category(), self._name, self._location, self._cost,
                self.__status, self.__borrower,
                self.__due_date.isoformat() if self.__due_date else None,
                json.dumps(self.extras_dict()))

    def restore_state(self, status, borrower, due_date):
        if status not in ("Available", "Borrowed", "Maintenance"):
            raise ValueError(f"Unknown status in database: {status}")
        self.__status, self.__borrower = status, borrower
        self.__due_date = date.fromisoformat(due_date) if due_date else None

    def update(self, name, location, cost, extras):
        self._name, self._location, self._cost = name, location, float(cost)
        self.set_extras(extras)

    @staticmethod
    def _clamp(x):
        return max(0.0, min(100.0, x))

    def __str__(self):
        return f"{self.category()} {self._asset_id}: {self._name}"


class Robot(Asset):
    PREFIX = "ROB"
    SERVICE_INTERVAL = 500
    MAX_CYCLES = 800
    FIELDS = [("op_hours", "Hours since service", float, 0.0),
              ("battery_cycles", "Battery cycles", int, 0)]

    def category(self): return "Robot"

    def health(self):
        return self._clamp(100 - self.op_hours / self.SERVICE_INTERVAL * 60
                           - self.battery_cycles / self.MAX_CYCLES * 40)

    def health_reason(self):
        return f"{self.op_hours:.0f}/{self.SERVICE_INTERVAL} h since service, {self.battery_cycles} battery cycles"

    def service(self):
        self.op_hours = 0.0


class Sensor(Asset):
    PREFIX = "SEN"
    CAL_INTERVAL = 180
    FIELDS = [("days_since_cal", "Days since calibration", int, 0),
              ("drift", "Measured drift (%)", float, 0.0)]

    def category(self): return "Sensor"

    def health(self):
        return self._clamp(100 - self.days_since_cal / self.CAL_INTERVAL * 70 - self.drift * 6)

    def health_reason(self):
        return f"Calibrated {self.days_since_cal} days ago, {self.drift:.1f}% drift"

    def service(self):
        self.days_since_cal, self.drift = 0, 0.0


class Actuator(Asset):
    PREFIX = "ACT"
    FIELDS = [("hours_used", "Hours used", float, 0.0),
              ("rated_life", "Rated life (h)", float, 1000.0),
              ("overheat_events", "Overheat events", int, 0)]

    def category(self): return "Actuator"

    def health(self):
        return self._clamp(100 - self.hours_used / self.rated_life * 85 - self.overheat_events * 5)

    def health_reason(self):
        return f"{self.hours_used:.0f}/{self.rated_life:.0f} h of rated life, {self.overheat_events} overheat events"

    def service(self):
        self.hours_used, self.overheat_events = 0.0, 0


class Machine(Asset):
    PREFIX = "MCH"
    FIELDS = [("hours_since_service", "Hours since service", float, 0.0),
              ("service_interval", "Service interval (h)", float, 200.0)]

    def category(self): return "Machine"

    def health(self):
        return self._clamp(100 - self.hours_since_service / self.service_interval * 100)

    def health_reason(self):
        return f"{self.hours_since_service:.0f}/{self.service_interval:.0f} h until next service"

    def service(self):
        self.hours_since_service = 0.0


class Tool(Asset):
    PREFIX = "TOL"
    CORROSION_PENALTY = {"None": 0, "Light": 10, "Moderate": 25, "Severe": 45}
    MATERIAL_FACTOR = {"Stainless steel": 0.5, "Chrome-vanadium": 0.8, "Carbon steel": 1.2}
    FIELDS = [("material", "Material", list(MATERIAL_FACTOR), "Chrome-vanadium"),
              ("wear", "Tip / edge wear (%)", float, 0.0),
              ("corrosion", "Corrosion", list(CORROSION_PENALTY), "None"),
              ("uses", "Times used", int, 0)]

    def category(self): return "Tool"

    def health(self):
        corrosion = self.CORROSION_PENALTY[self.corrosion] * self.MATERIAL_FACTOR[self.material]
        return self._clamp(100 - self.wear * 0.7 - corrosion - min(self.uses / 40, 10))

    def health_reason(self):
        rust = "no corrosion" if self.corrosion == "None" else f"{self.corrosion.lower()} corrosion"
        return f"{self.wear:.0f}% tip wear, {rust} ({self.material.lower()})"

    def service(self):
        self.corrosion = "None"


class Electronics(Asset):
    PREFIX = "ELC"
    LIFESPAN = 72
    FIELDS = [("age_months", "Age (months)", int, 0),
              ("faults", "Reported faults", int, 0)]

    def category(self): return "Electronics"

    def health(self):
        return self._clamp(100 - self.age_months / self.LIFESPAN * 40 - self.faults * 18)

    def health_reason(self):
        return f"{self.age_months} months old, {self.faults} reported fault(s)"

    def service(self):
        self.faults = 0


ASSET_TYPES = {cls.__name__: cls for cls in (Robot, Sensor, Actuator, Machine, Tool, Electronics)}


class User(ABC):

    def __init__(self, username, password, full_name, team=None):
        self.username = username
        self.full_name = full_name
        self.team = team
        self.__salt = username
        self.__password_hash = self.__hash(password)

    def __hash(self, password):
        return hashlib.sha256((self.__salt + password).encode()).hexdigest()

    def verify_password(self, password):
        return self.__hash(password) == self.__password_hash

    @abstractmethod
    def role(self): ...

    @abstractmethod
    def can_manage(self):
        pass

    @abstractmethod
    def can_delete(self): ...

    @abstractmethod
    def borrow_limit(self):
        pass

    @abstractmethod
    def can_lend_to(self, other):
        pass

    def sees_loans_of(self, other):
        return self.can_lend_to(other)


class President(User):
    def role(self): return "Lab President"
    def can_manage(self): return True
    def can_delete(self): return True
    def borrow_limit(self): return None
    def can_lend_to(self, other): return True


class VicePresident(President):
    def role(self): return "Vice President"
    def can_delete(self): return False


class TeamHead(User):
    def role(self): return f"Head · {self.team}"
    def can_manage(self): return True
    def can_delete(self): return False
    def borrow_limit(self): return 6
    def can_lend_to(self, other): return other.team == self.team


class Student(User):
    def role(self): return f"Student · {self.team}"
    def can_manage(self): return False
    def can_delete(self): return False
    def borrow_limit(self): return 3
    def can_lend_to(self, other): return other is self


ROLE_CLASSES = {"President": President, "VicePresident": VicePresident,
                "TeamHead": TeamHead, "Student": Student}

ACCOUNTS = [
    ('President'     , 'Fahd AboELnasr'   , '-'                 , 'fahd.aboelnasr'       , 'lidar$2710'),
    ('VicePresident' , 'Belal Atef '      , '-'                 , 'belal.atef'           , 'piston&2310'),
    ('TeamHead'      , 'Omar Khaled'      , 'Navigation'        , 'omar.khaled'           , 'Motor%7891'),
    ('Student'       , 'Ahmed Hassan'     , 'Navigation'        , 'ahmed.hassan'          , 'Kernel%9042'),
    ('Student'       , 'Mona Adel'        , 'Navigation'        , 'mona.adel'             , 'Kernel!4931'),
    ('Student'       , 'Ziad Fathy'       , 'Navigation'        , 'ziad.fathy'            , 'Servo%2322'),
    ('Student'       , 'Nada Saber'       , 'Navigation'        , 'nada.saber'            , 'Lidar$2606'),
    ('Student'       , 'Karim Mostafa'    , 'Navigation'        , 'karim.mostafa'         , 'Encoder#9032'),
    ('TeamHead'      , 'Salma Ibrahim'    , 'Manipulation'      , 'salma.ibrahim'         , 'Orbit$4444'),
    ('Student'       , 'Ali Samir'        , 'Manipulation'      , 'ali.samir'             , 'Volt$6696'),
    ('Student'       , 'Hana Sherif'      , 'Manipulation'      , 'hana.sherif'           , 'Robot!9414'),
    ('Student'       , 'Mostafa Gamal'    , 'Manipulation'      , 'mostafa.gamal'         , 'Vector#6577'),
    ('Student'       , 'Rana Tawfik'      , 'Manipulation'      , 'rana.tawfik'           , 'Torque%9815'),
    ('Student'       , 'Adham Nabil'      , 'Manipulation'      , 'adham.nabil'           , 'Laser$8494'),
    ('TeamHead'      , 'Youssef Tarek'    , 'Aerial Robotics'   , 'youssef.tarek'         , 'Pixel&6062'),
    ('Student'       , 'Mariam Fawzy'     , 'Aerial Robotics'   , 'mariam.fawzy'          , 'Servo&7043'),
    ('Student'       , 'Nour Eldin'       , 'Aerial Robotics'   , 'nour.eldin'            , 'Robot!7917'),
    ('Student'       , 'Seif Ashraf'      , 'Aerial Robotics'   , 'seif.ashraf'           , 'Torque!9166'),
    ('Student'       , 'Farida Magdy'     , 'Aerial Robotics'   , 'farida.magdy'          , 'Lidar!9296'),
    ('Student'       , 'Hamza Wael'       , 'Aerial Robotics'   , 'hamza.wael'            , 'Pulse!7523'),
    ('TeamHead'      , 'Malak Essam'      , 'Embedded Systems'  , 'malak.essam'           , 'Piston$7880'),
    ('Student'       , 'Amr Reda'         , 'Embedded Systems'  , 'amr.reda'              , 'Kernel!9404'),
    ('Student'       , 'Jana Hesham'      , 'Embedded Systems'  , 'jana.hesham'           , 'Piston#4678'),
    ('Student'       , 'Belal Sayed'      , 'Embedded Systems'  , 'belal.sayed'           , 'Pixel#9572'),
    ('Student'       , 'Habiba Yasser'    , 'Embedded Systems'  , 'habiba.yasser'         , 'Orbit#8035'),
    ('Student'       , 'Marwan Lotfy'     , 'Embedded Systems'  , 'marwan.lotfy'          , 'Gimbal@8898'),
    ('TeamHead'      , 'Khaled Anwar'     , 'Computer Vision'   , 'khaled.anwar'          , 'Motor#8484'),
    ('Student'       , 'Yasmin Fouad'     , 'Computer Vision'   , 'yasmin.fouad'          , 'Orbit!9939'),
    ('Student'       , 'Tarek Zaki'       , 'Computer Vision'   , 'tarek.zaki'            , 'Sensor%7587'),
    ('Student'       , 'Dina Raafat'      , 'Computer Vision'   , 'dina.raafat'           , 'Orbit$9980'),
    ('Student'       , 'Abdelrahman Said' , 'Computer Vision'   , 'abdelrahman.said'      , 'Vector%8846'),
    ('Student'       , 'Rowan Galal'      , 'Computer Vision'   , 'rowan.galal'           , 'Volt!4318'),
    ('TeamHead'      , 'Hossam Farouk'    , 'Mechanical Design' , 'hossam.farouk'         , 'Laser$1151'),
    ('Student'       , 'Nourhan Adly'     , 'Mechanical Design' , 'nourhan.adly'          , 'Gear@8507'),
    ('Student'       , 'Ibrahim Helmy'    , 'Mechanical Design' , 'ibrahim.helmy'         , 'Piston!6897'),
    ('Student'       , 'Shahd Kamal'      , 'Mechanical Design' , 'shahd.kamal'           , 'Joint$8955'),
    ('Student'       , 'Mahmoud Osama'    , 'Mechanical Design' , 'mahmoud.osama'         , 'Encoder%9145'),
    ('Student'       , 'Lina Wagdy'       , 'Mechanical Design' , 'lina.wagdy'            , 'Chassis%1550'),
]


def default_db_path():
    if getattr(sys, "frozen", False):
        folder = os.path.dirname(sys.executable)
    else:
        folder = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(folder, "lab.db")


class Database:

    def __init__(self, path):
        self.__conn = sqlite3.connect(path)
        self.__conn.execute("""
            CREATE TABLE IF NOT EXISTS assets (
                id        TEXT PRIMARY KEY,
                type      TEXT NOT NULL,
                name      TEXT NOT NULL,
                location  TEXT,
                cost      REAL,
                status    TEXT NOT NULL,
                borrower  TEXT,
                due_date  TEXT,
                extras    TEXT
            )""")
        self.__conn.commit()

    def is_empty(self):
        return self.__conn.execute("SELECT COUNT(*) FROM assets").fetchone()[0] == 0

    def load_all(self):
        return self.__conn.execute(
            "SELECT id, type, name, location, cost, status, borrower, due_date, extras "
            "FROM assets ORDER BY id").fetchall()

    def save(self, asset):
        self.__conn.execute("INSERT OR REPLACE INTO assets VALUES (?,?,?,?,?,?,?,?,?)", asset.to_record())
        self.__conn.commit()

    def save_many(self, assets):
        self.__conn.executemany("INSERT OR REPLACE INTO assets VALUES (?,?,?,?,?,?,?,?,?)",
                                [a.to_record() for a in assets])
        self.__conn.commit()

    def delete(self, asset_id):
        self.__conn.execute("DELETE FROM assets WHERE id = ?", (asset_id,))
        self.__conn.commit()


class LabManager:
    def __init__(self, db_path=None, seed=7):
        self.__assets = {}
        self.__counters = {}
        self.__users = {}
        for role, name, team, username, password in ACCOUNTS:
            self.__users[username] = ROLE_CLASSES[role](username, password, name,
                                                        None if team == "-" else team)
        self.__db = Database(db_path or default_db_path())
        if self.__db.is_empty():
            self._seed_data(random.Random(seed))
            self.__db.save_many(self.__assets.values())
        else:
            self._load()

    def _load(self):
        for (aid, type_name, name, loc, cost, status, borrower, due, extras) in self.__db.load_all():
            cls = ASSET_TYPES.get(type_name)
            if cls is None:
                continue
            asset = cls(aid, name, loc, cost)
            asset.set_extras(json.loads(extras or "{}"))
            asset.restore_state(status, borrower, due)
            self.__assets[aid] = asset
            prefix, _, num = aid.partition("-")
            if num.isdigit():
                self.__counters[prefix] = max(self.__counters.get(prefix, 0), int(num))

    def _save(self, asset):
        self.__db.save(asset)

    def login(self, username, password):
        user = self.__users.get(username.lower())
        return user if user and user.verify_password(password) else None

    def users(self):
        return list(self.__users.values())

    def user_by_name(self, full_name):
        return next((u for u in self.__users.values() if u.full_name == full_name), None)

    def borrowers_for(self, user):
        return [u.full_name for u in self.__users.values() if user.can_lend_to(u)]

    def teams(self):
        return sorted({u.team for u in self.__users.values() if u.team})

    def _new_id(self, cls):
        self.__counters[cls.PREFIX] = self.__counters.get(cls.PREFIX, 0) + 1
        return f"{cls.PREFIX}-{self.__counters[cls.PREFIX]:03d}"

    def create_asset(self, type_name, name, location, cost, extras=None):
        cls = ASSET_TYPES[type_name]
        asset = cls(self._new_id(cls), name, location, cost)
        asset.set_extras(extras or {})
        self.__assets[asset.asset_id] = asset
        if hasattr(self, "_LabManager__db"):
            self._save(asset)
        return asset

    def update_asset(self, asset_id, name, location, cost, extras):
        asset = self.get(asset_id)
        asset.update(name, location, cost, extras)
        self._save(asset)

    def send_to_maintenance(self, asset_id):
        asset = self.get(asset_id)
        asset.send_to_maintenance()
        self._save(asset)

    def finish_maintenance(self, asset_id):
        asset = self.get(asset_id)
        asset.finish_maintenance()
        self._save(asset)

    def get(self, asset_id):
        return self.__assets[asset_id]

    def delete(self, asset_id):
        if self.__assets[asset_id].status == "Borrowed":
            raise ValueError("Cannot delete an item that is currently borrowed.")
        del self.__assets[asset_id]
        self.__db.delete(asset_id)

    def all(self):
        return list(self.__assets.values())

    def search(self, text="", category="All", status="All"):
        text = text.lower().strip()
        out = []
        for a in self.__assets.values():
            if category != "All" and a.category() != category:
                continue
            if status != "All" and a.display_status != status:
                continue
            hay = f"{a.asset_id} {a.name} {a.location} {a.borrower or ''} {a.category()}".lower()
            if text and text not in hay:
                continue
            out.append(a)
        return out

    def borrowed_by(self, borrower):
        return [a for a in self.__assets.values() if a.borrower == borrower]

    def borrow(self, asset_id, borrower, days, user):
        person = self.user_by_name(borrower)
        if person is None or not user.can_lend_to(person):
            raise ValueError(f"You are not allowed to borrow items for {borrower}.")
        limit = person.borrow_limit()
        if limit is not None and len(self.borrowed_by(borrower)) >= limit:
            raise ValueError(f"Borrow limit reached ({limit} items). Return something first.")
        asset = self.get(asset_id)
        asset.borrow(borrower, date.today() + timedelta(days=int(days)))
        self._save(asset)

    def return_asset(self, asset_id):
        asset = self.get(asset_id)
        asset.return_asset()
        self._save(asset)

    def items(self, category="All"):
        return [a for a in self.__assets.values() if category == "All" or a.category() == category]

    def stats(self, category="All", attention_below=40):
        items = self.items(category)
        return {
            "total": len(items),
            "available": sum(a.display_status == "Available" for a in items),
            "borrowed": sum(a.status == "Borrowed" for a in items),
            "overdue": sum(a.is_overdue for a in items),
            "maintenance": sum(a.status == "Maintenance" for a in items),
            "attention": sum(a.health() < attention_below for a in items),
            "value": sum(a.cost for a in items),
            "avg_health": sum(a.health() for a in items) / len(items) if items else 0,
        }

    def status_breakdown(self, category="All"):
        out = {s: 0 for s in STATUS_COLORS}
        for a in self.items(category):
            out[a.display_status] += 1
        return out

    def count_by_category(self):
        out = {c: 0 for c in ASSET_TYPES}
        for a in self.all():
            out[a.category()] += 1
        return out

    def avg_health_by_category(self):
        out = {}
        for c in ASSET_TYPES:
            hs = [a.health() for a in self.all() if a.category() == c]
            out[c] = sum(hs) / len(hs) if hs else 0
        return out

    def needs_attention(self, category="All", below=40):
        return sorted((a for a in self.items(category) if a.health() < below), key=lambda a: a.health())

    def overdue(self, category="All"):
        return sorted((a for a in self.items(category) if a.is_overdue), key=lambda a: a.due_date)

    def _seed_data(self, rng):
        catalog = {
            "Robot": (["UR3e Cobot", "4-DOF Arm", "TurtleBot 4", "Line Follower Kit", "Hexapod Kit",
                       "Quadruped Robot Dog", "Mecanum AGV Base", "F450 Drone", "SCARA Arm",
                       "Delta Pick Robot", "Self-Balancing Robot", "Omni-Wheel Base"],
                      12, (8000, 450000), ["Robot Bay", "Bench 1", "Bench 2", "Bench 3"]),
            "Sensor": (["HC-SR04 Ultrasonic", "MPU6050 IMU", "RPLidar A1", "RealSense D435",
                        "Load Cell 5 kg", "Sharp IR GP2Y0A21", "Rotary Encoder 600PPR", "Hall Sensor A3144",
                        "K-Type Thermocouple", "BMP280 Barometer", "VL53L0X ToF", "ACS712 Current Sensor",
                        "FSR402 Force Sensor", "TCS3200 Color Sensor"],
                       18, (60, 25000), ["Drawer D1", "Drawer D2", "Drawer D3", "Cabinet E1"]),
            "Actuator": (["Servo MG996R", "Servo SG90", "Stepper NEMA17", "Stepper NEMA23",
                          "12V DC Gear Motor", "Linear Actuator 100 mm", "Dynamixel AX-12A",
                          "BLDC 2212 Motor", "12V Solenoid", "Pneumatic Cylinder", "Vacuum Pump"],
                         18, (90, 6000), ["Shelf B1", "Shelf B2", "Shelf B3", "Drawer D4"]),
            "Machine": (["Ender-3 3D Printer", "Prusa MK4 Printer", "60W Laser Cutter", "CNC Router 3018",
                         "Soldering Station", "Bench Power Supply", "Digital Oscilloscope", "Drill Press",
                         "Band Saw", "Hot-Air Rework Station", "PCB Milling Machine"],
                        12, (3000, 120000), ["Workshop", "Bench 1", "Bench 4", "Fab Lab"]),
            "Tool": (["Phillips Screwdriver PH2", "Flathead Screwdriver 5 mm", "Precision Screwdriver Set",
                      "Hex Key Set", "Torx Screwdriver Set", "Needle-Nose Pliers", "Wire Stripper",
                      "Flush Side Cutter", "Crimping Tool", "Adjustable Wrench", "Combination Wrench 10 mm",
                      "Socket Set", "Hacksaw", "Digital Caliper", "ESD Tweezers", "Claw Hammer", "File Set"],
                     24, (40, 3500), ["Tool Wall", "Tool Cabinet", "Drawer D5", "Drawer D6"]),
            "Electronics": (["Arduino Uno", "Arduino Mega", "ESP32 DevKit", "Raspberry Pi 5",
                             "Raspberry Pi Pico", "STM32 Nucleo", "Jetson Nano", "L298N Motor Driver",
                             "TB6600 Stepper Driver", "LiPo Battery 3S", "Logic Analyzer", "Breadboard Kit"],
                            20, (150, 15000), ["Cabinet E2", "Cabinet E3", "Shelf C1", "Shelf C2"]),
        }
        members = [u.full_name for u in self.__users.values() if u.team]
        for type_name, (names, count, (lo, hi), locations) in catalog.items():
            for _ in range(count):
                a = self.create_asset(type_name, rng.choice(names), rng.choice(locations),
                                      round(rng.uniform(lo, hi), -1), self._random_extras(type_name, rng))
                roll = rng.random()
                if roll < 0.24 and a.health() >= 15:
                    a.borrow(rng.choice(members), date.today() + timedelta(days=rng.randint(-6, 12)))
                elif roll > 0.92:
                    a.send_to_maintenance()

    @staticmethod
    def _random_extras(type_name, rng):
        r = rng
        if type_name == "Robot":
            return {"op_hours": r.triangular(0, 540, 110), "battery_cycles": int(r.triangular(0, 760, 140))}
        if type_name == "Sensor":
            return {"days_since_cal": int(r.triangular(0, 250, 35)), "drift": round(r.triangular(0, 5, 0.6), 1)}
        if type_name == "Actuator":
            life = r.choice([800, 1000, 1500, 2000])
            return {"hours_used": r.triangular(0, life * 1.05, life * 0.2), "rated_life": life,
                    "overheat_events": r.choice([0, 0, 0, 1, 2, 3])}
        if type_name == "Machine":
            interval = r.choice([150, 200, 300, 500])
            return {"hours_since_service": r.triangular(0, interval * 1.1, interval * 0.25), "service_interval": interval}
        if type_name == "Tool":
            return {"material": r.choice(list(Tool.MATERIAL_FACTOR)), "wear": r.triangular(0, 85, 12),
                    "corrosion": r.choices(list(Tool.CORROSION_PENALTY), [55, 25, 12, 8])[0],
                    "uses": r.randint(0, 500)}
        return {"age_months": r.randint(1, 70), "faults": r.choice([0, 0, 0, 0, 1, 1, 2, 3])}


class F:
    family, semi, mono = "Segoe UI", None, "Consolas"

    @classmethod
    def init(cls, root):
        fams = {f.lower(): f for f in tkfont.families(root)}

        def pick(*names, default=None):
            return next((fams[n.lower()] for n in names if n.lower() in fams), default)

        cls.family = pick("Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", "Helvetica", "Arial",
                          default="TkDefaultFont")
        cls.semi = pick("Segoe UI Semibold", "Inter SemiBold", "Inter Semi Bold")
        cls.mono = pick("Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", default="Courier")


def font(size, weight="normal"):
    if weight == "semi":
        return (F.semi, size) if F.semi else (F.family, size, "bold")
    return (F.family, size, "bold") if weight == "bold" else (F.family, size)


def mono(size, weight="normal"):
    return (F.mono, size, "bold") if weight == "bold" else (F.mono, size)


_FONTS = {}


def measure(text, fnt):
    f = _FONTS.get(fnt)
    if f is None:
        f = _FONTS[fnt] = tkfont.Font(font=fnt)
    return f.measure(text)


def truncate(text, fnt, max_w):
    text = str(text)
    if measure(text, fnt) <= max_w:
        return text
    while text and measure(text + "…", fnt) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def clamp(v, lo=0.0, hi=1.0):
    return lo if v < lo else hi if v > hi else v


def _rgb(c):
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def _hex(r, g, b):
    return "#%02x%02x%02x" % (min(255, int(r + .5)), min(255, int(g + .5)), min(255, int(b + .5)))


def mix(c1, c2, t):
    a, b = _rgb(c1), _rgb(c2)
    return _hex(*(x + (y - x) * t for x, y in zip(a, b)))


def health_color(h):
    return GOOD if h >= 70 else INFO if h >= 40 else WARN if h >= 15 else BAD


def avatar_color(name):
    return AVATAR_COLORS[sum(map(ord, name or "?")) % len(AVATAR_COLORS)]


def initials(name):
    return "".join(p[0] for p in (name or "?").split()[:2]).upper()


_IMG = {}
_SS = [(i + 0.5) / 4 for i in range(4)]


def _photo(rows, w, h):
    img = tk.PhotoImage(width=w, height=h)
    img.put(" ".join("{" + " ".join(r) + "}" for r in rows))
    return img


def _corner_images(r, fill, border, bg):
    key = ("corner", r, fill, border, bg)
    if key in _IMG:
        return _IMG[key]
    fc, gc = _rgb(fill), _rgb(bg)
    bc = _rgb(border) if border else None
    rows = []
    for y in range(r):
        row = []
        for x in range(r):
            nf = nb = ng = 0
            for oy in _SS:
                dy = r - (y + oy)
                for ox in _SS:
                    d = math.hypot(r - (x + ox), dy)
                    if d > r:
                        ng += 1
                    elif bc and d > r - 1:
                        nb += 1
                    else:
                        nf += 1
            row.append(_hex(*((fc[k] * nf + (bc[k] * nb if bc else 0) + gc[k] * ng) / 16 for k in range(3))))
        rows.append(row)
    tl = rows
    tr = [rw[::-1] for rw in tl]
    bl = tl[::-1]
    br = [rw[::-1] for rw in bl]
    _IMG[key] = tuple(_photo(x, r, r) for x in (tl, tr, bl, br))
    return _IMG[key]


def draw_round(c, x0, y0, x1, y1, r, fill, bg, border=None, tags=(), bg_right=None):
    x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    r = int(max(0, min(r, w // 2, h // 2)))
    if r < 2:
        c.create_rectangle(x0, y0, x1, y1, fill=fill, outline="", width=0, tags=tags)
        return
    tl, tr, bl, br = _corner_images(r, fill, border, bg)
    if bg_right and bg_right != bg:
        _, tr, _, br = _corner_images(r, fill, border, bg_right)
    c.create_rectangle(x0 + r, y0, x1 - r, y1, fill=fill, outline="", width=0, tags=tags)
    c.create_rectangle(x0, y0 + r, x1, y1 - r, fill=fill, outline="", width=0, tags=tags)
    c.create_image(x0, y0, image=tl, anchor="nw", tags=tags)
    c.create_image(x1 - r, y0, image=tr, anchor="nw", tags=tags)
    c.create_image(x0, y1 - r, image=bl, anchor="nw", tags=tags)
    c.create_image(x1 - r, y1 - r, image=br, anchor="nw", tags=tags)
    if border:
        for box in ((x0 + r, y0, x1 - r, y0 + 1), (x0 + r, y1 - 1, x1 - r, y1),
                    (x0, y0 + r, x0 + 1, y1 - r), (x1 - 1, y0 + r, x1, y1 - r)):
            c.create_rectangle(*box, fill=border, outline="", width=0, tags=tags)


def round_image(w, h, r, fill, bg, fill2=None, border=None, bw=1):
    w, h = max(1, int(w)), max(1, int(h))
    r = int(min(r, w / 2, h / 2))
    key = ("ri", w, h, r, fill, bg, fill2, border, bw)
    if key in _IMG:
        return _IMG[key]
    gc = _rgb(bg)
    bc = _rgb(border) if border else None
    cols = [_rgb(mix(fill, fill2, x / max(w - 1, 1))) if fill2 else _rgb(fill) for x in range(w)]
    hex_cols = [_hex(*c) for c in cols]
    hex_b = _hex(*bc) if bc else None
    rows = []
    for y in range(h):
        cy = r if y < r else (h - r if y >= h - r else None)
        edge_y = bc is not None and (y < bw or y >= h - bw)
        row = []
        for x in range(w):
            cx = r if x < r else (w - r if x >= w - r else None)
            if cy is not None and cx is not None and r > 0:
                fc = cols[x]
                nf = nb = ng = 0
                for oy in _SS:
                    dy = (y + oy) - cy
                    for ox in _SS:
                        d = math.hypot((x + ox) - cx, dy)
                        if d > r:
                            ng += 1
                        elif bc and d > r - bw:
                            nb += 1
                        else:
                            nf += 1
                row.append(_hex(*((fc[k] * nf + (bc[k] * nb if bc else 0) + gc[k] * ng) / 16 for k in range(3))))
            elif edge_y or (bc is not None and (x < bw or x >= w - bw)):
                row.append(hex_b)
            else:
                row.append(hex_cols[x])
        rows.append(row)
    _IMG[key] = _photo(rows, w, h)
    return _IMG[key]


def ring_image(size, bg, r_out, thick, segments, track=None, caps=False):
    key = ("ring", size, bg, r_out, thick, tuple(segments), track, caps)
    if key in _IMG:
        return _IMG[key]
    c = size / 2
    gc = _rgb(bg)
    parts = []
    if track:
        parts.append((track[0], track[1], _rgb(track[2]), r_out, r_out - thick))
    for s, span, col, grow in segments:
        parts.append((s, span, _rgb(col), r_out + grow, r_out - thick - grow * 0.5))
    rmax = max(p[3] for p in parts) + 1.5 if parts else 0
    rmin = min(p[4] for p in parts) - 1.5 if parts else 0
    bg_hex = _hex(*gc)
    rows = []
    for y in range(size):
        dy = y + 0.5 - c
        row = []
        for x in range(size):
            dx = x + 0.5 - c
            d = math.hypot(dx, dy)
            if d > rmax or d < rmin:
                row.append(bg_hex)
                continue
            a = math.degrees(math.atan2(dx, -dy)) % 360
            col = gc
            for s, span, pc, ro, ri in parts:
                radial = clamp(ro - d + .5) * clamp(d - ri + .5)
                da = (a - s) % 360
                if caps:
                    cov = radial if da <= span else 0.0
                    rm, cr = (ro + ri) / 2, (ro - ri) / 2
                    for ang in (s, s + span):
                        t = math.radians(ang)
                        cov = max(cov, clamp(cr - math.hypot(dx - rm * math.sin(t), dy + rm * math.cos(t)) + .5))
                elif span >= 359.9:
                    cov = radial
                else:
                    ang_d = min(da, span - da) if da <= span else -min(da - span, 360 - da)
                    cov = radial * clamp(math.radians(ang_d) * d + .5)
                if cov > 0:
                    col = tuple(col[k] + (pc[k] - col[k]) * cov for k in range(3))
            row.append(_hex(*col))
        rows.append(row)
    _IMG[key] = _photo(rows, size, size)
    return _IMG[key]


def gauge_image(size, thick, pct, color, bg, track=TRACK):
    pct = clamp(pct / 100)
    segs = [(225, 270 * pct, color, 0)] if pct > 0.004 else []
    return ring_image(size, bg, size / 2 - 2, thick, segs, track=(225, 270, track), caps=True)


def ease_out(t):
    return 1 - (1 - t) ** 3


def ease_in_out(t):
    return 4 * t ** 3 if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def animate(widget, duration, step, done=None, key="main", ease=ease_out):
    tokens = widget.__dict__.setdefault("_anim_tokens", {})
    token = object()
    tokens[key] = token
    start = time.perf_counter()

    def tick():
        try:
            if tokens.get(key) is not token or not widget.winfo_exists():
                return
        except tk.TclError:
            return
        t = min(1.0, (time.perf_counter() - start) * 1000 / max(duration, 1))
        step(ease(t))
        if t < 1:
            widget.after(16, tick)
        elif done:
            done()

    tick()


def draw_icon(c, name, x, y, s=16, color=TEXT, w=2, tags=()):
    h = s / 2
    kw = dict(fill=color, width=w, capstyle="round", joinstyle="round", tags=tags)
    arrow = dict(arrowshape=(5, 6, 2.5))

    def L(*pts, **extra):
        return c.create_line(*pts, **{**kw, **extra})

    def O(x0, y0, x1, y1, fill=""):
        return c.create_oval(x0, y0, x1, y1, outline=color, width=w, fill=fill, tags=tags)

    def R(x0, y0, x1, y1):
        return c.create_rectangle(x0, y0, x1, y1, outline=color, width=w, tags=tags)

    def dot(cx, cy, r=1.3):
        c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline="", tags=tags)

    if name == "dashboard":
        g = 1.5
        for ax, ay, bx, by in ((x - h, y - h, x - g, y - g), (x + g, y - h, x + h, y - g),
                               (x - h, y + g, x - g, y + h), (x + g, y + g, x + h, y + h)):
            R(ax, ay, bx, by)
    elif name == "box":
        R(x - h, y - h + 2, x + h, y + h)
        L(x - h, y - h + 6, x + h, y - h + 6)
        L(x - 2.5, y + 1.5, x + 2.5, y + 1.5)
    elif name == "loans":
        L(x - h, y - 3.5, x + h, y - 3.5, arrow="last", **arrow)
        L(x + h, y + 3.5, x - h, y + 3.5, arrow="last", **arrow)
    elif name == "logout":
        L(x - 1, y - h, x - h, y - h, x - h, y + h, x - 1, y + h)
        L(x - 2, y, x + h + 1, y, arrow="last", **arrow)
    elif name == "search":
        O(x - h, y - h, x + h * .35, y + h * .35)
        L(x + h * .3, y + h * .3, x + h, y + h)
    elif name == "plus":
        L(x - h + 1, y, x + h - 1, y)
        L(x, y - h + 1, x, y + h - 1)
    elif name == "refresh":
        c.create_arc(x - h + 1, y - h + 1, x + h - 1, y + h - 1, start=70, extent=290, style="arc",
                     outline=color, width=w, tags=tags)
        px, py = x + (h - 1) * math.cos(math.radians(70)), y - (h - 1) * math.sin(math.radians(70))
        L(px - 4, py - 2.5, px + 1, py, arrow="last", **arrow)
    elif name == "check":
        L(x - h + 1, y, x - 2, y + h - 3, x + h - 1, y - h + 3)
    elif name == "x":
        L(x - h + 3, y - h + 3, x + h - 3, y + h - 3)
        L(x + h - 3, y - h + 3, x - h + 3, y + h - 3)
    elif name == "alert":
        c.create_polygon(x, y - h, x + h, y + h - 1, x - h, y + h - 1, outline=color, fill="", width=w,
                         joinstyle="round", tags=tags)
        L(x, y - 2, x, y + 2)
        dot(x, y + h - 4)
    elif name == "info":
        O(x - h, y - h, x + h, y + h)
        L(x, y - 1, x, y + 3.5)
        dot(x, y - 4)
    elif name == "wrench":
        L(x - h + 1, y + h - 1, x + 1.5, y - 1.5)
        c.create_arc(x - 1, y - h, x + h, y + 1, start=200, extent=280, style="arc", outline=color, width=w,
                     tags=tags)
    elif name == "edit":
        c.create_polygon(x - h + 1, y + h - 1, x - h + 1.5, y + h - 5, x + h - 5, y - h + 1.5, x + h - 1.5,
                         y - h + 5, x - h + 5, y + h - 1.5, outline=color, fill="", width=w, joinstyle="round",
                         tags=tags)
        L(x + h - 7.5, y - h + 4, x + h - 4, y - h + 7.5, width=max(1, w - .4))
    elif name == "trash":
        R(x - h + 2.5, y - h + 5, x + h - 2.5, y + h)
        L(x - h, y - h + 3, x + h, y - h + 3)
        L(x - 2.5, y - h + .5, x + 2.5, y - h + .5)
    elif name in ("eye", "eye_off"):
        O(x - h, y - h * .62, x + h, y + h * .62)
        c.create_oval(x - 2.5, y - 2.5, x + 2.5, y + 2.5, fill=color, outline="", tags=tags)
        if name == "eye_off":
            L(x - h + 1, y + h - 1, x + h - 1, y - h + 1)
    elif name == "user":
        O(x - 3.5, y - h, x + 3.5, y - h + 7)
        c.create_arc(x - h + 1, y + 1, x + h - 1, y + 2 * h + 2, start=0, extent=180, style="arc", outline=color,
                     width=w, tags=tags)
    elif name == "lock":
        R(x - h + 1.5, y - 1, x + h - 1.5, y + h)
        c.create_arc(x - h + 4, y - h, x + h - 4, y + 5, start=0, extent=180, style="arc", outline=color, width=w,
                     tags=tags)
    elif name == "clock":
        O(x - h, y - h, x + h, y + h)
        L(x, y - h + 4, x, y, x + 3, y + 2)
    elif name == "bell":
        c.create_arc(x - h + 2.5, y - h + 1, x + h - 2.5, y + 5, start=0, extent=180, style="arc", outline=color,
                     width=w, tags=tags)
        L(x - h + 2.5, y + 2, x - h + 2.5, y + h - 3, x - h, y + h - 3, x + h, y + h - 3, x + h - 2.5, y + h - 3,
          x + h - 2.5, y + 2)
        L(x - 1.5, y + h, x + 1.5, y + h)
    elif name == "arrow_right":
        L(x - h, y, x + h, y, arrow="last", **arrow)
    elif name == "arrow_up_right":
        L(x - h + 2, y + h - 2, x + h - 2, y - h + 2)
        L(x - 1, y - h + 2, x + h - 2, y - h + 2, x + h - 2, y + 1)
    elif name == "chev_down":
        L(x - 4, y - 2, x, y + 2, x + 4, y - 2)
    elif name == "chev_right":
        L(x - 2, y - 4, x + 2, y, x - 2, y + 4)
    elif name == "calendar":
        R(x - h, y - h + 2, x + h, y + h)
        L(x - h, y - h + 6.5, x + h, y - h + 6.5)
        L(x - 3, y - h, x - 3, y - h + 3)
        L(x + 3, y - h, x + 3, y - h + 3)
    elif name == "return":
        L(x + h - 1, y - h + 2, x + h - 1, y + 1, x - h + 1, y + 1, arrow="last", **arrow)
    elif name == "pulse":
        L(x - h, y, x - 3.5, y, x - 1.5, y - h + 2, x + 1.5, y + h - 2, x + 3.5, y, x + h, y)
    elif name == "check_circle":
        O(x - h, y - h, x + h, y + h)
        L(x - 3.5, y, x - 1, y + 2.5, x + 3.5, y - 2.5)
    elif name == "layers":
        c.create_polygon(x, y - h, x + h, y - h / 2 + 1, x, y, x - h, y - h / 2 + 1, outline=color, fill="",
                         width=w, joinstyle="round", tags=tags)
        L(x - h, y + 1, x, y + h / 2 + 1, x + h, y + 1)
    elif name == "spark":
        L(x - h + 2, y + h - 2, x - 2, y - 1, x + 3, y - h + 3)
        L(x + 3, y - h + 3, x + h - 1, y - h + 1)
        c.create_oval(x - 4, y - 3, x, y + 1, fill=color, outline="", tags=tags)
        L(x - h, y + h - 1, x - h + 5, y + h - 1)
    elif name == "slash":
        L(x - h + 2, y + h - 2, x + h - 2, y - h + 2)


def parent_bg(w):
    try:
        return w.cget("bg")
    except (tk.TclError, AttributeError):
        return BG


def _descendants(w):
    for child in w.winfo_children():
        yield child
        yield from _descendants(child)


def recolor(w, old, new):
    for ch in w.winfo_children():
        if isinstance(ch, RoundBox):
            if ch.outer_bg == old:
                ch.set_bg(new)
            if ch.fill == old:
                ch.set_style(fill=new)
            continue
        if hasattr(ch, "set_bg"):
            if ch.cget("bg") == old:
                ch.set_bg(new)
            continue
        try:
            if ch.cget("bg") == old:
                ch.config(bg=new)
        except tk.TclError:
            pass
        recolor(ch, old, new)


class RoundBox(tk.Canvas):
    _KEEP = object()

    def __init__(self, parent, fill=CARD, border=BORDER, radius=16, pad=16, fit=False, bg=None, **kw):
        self.outer_bg = bg or parent_bg(parent)
        kw.setdefault("width", 2 * pad + 4)
        kw.setdefault("height", 2 * pad + 4)
        super().__init__(parent, bg=self.outer_bg, highlightthickness=0, bd=0, **kw)
        self.fill, self.border, self.radius, self.pad, self.fit = fill, border, radius, pad, fit
        self.inner = tk.Frame(self, bg=fill)
        self._win = self.create_window(pad, pad, window=self.inner, anchor="nw")
        self.bind("<Configure>", self._resize)
        if fit:
            self.inner.bind("<Configure>", self._fit, add="+")

    def _resize(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("shape")
        draw_round(self, 0, 0, w, h, self.radius, self.fill, self.outer_bg, self.border, tags="shape")
        self.tag_lower("shape")
        iw = max(1, w - 2 * self.pad)
        if self.fit:
            self.itemconfig(self._win, width=iw)
        else:
            self.itemconfig(self._win, width=iw, height=max(1, h - 2 * self.pad))

    def _fit(self, _e=None):
        h = self.inner.winfo_reqheight() + 2 * self.pad
        if int(float(self.cget("height"))) != h:
            self.configure(height=h)

    def set_style(self, fill=None, border=_KEEP):
        if fill and fill != self.fill:
            old, self.fill = self.fill, fill
            if self.inner.cget("bg") == old:
                self.inner.config(bg=fill)
            recolor(self.inner, old, fill)
        if border is not RoundBox._KEEP:
            self.border = border
        self._resize()

    def set_bg(self, color):
        self.outer_bg = color
        self.config(bg=color)
        self._resize()

    def raise_widget(self):
        self.tk.call("raise", self._w)


def make_clickable(box, command, hover=CARD_ALT, on_hover=None):
    normal = box.fill

    def inside(w):
        while w is not None:
            if w is box:
                return True
            w = getattr(w, "master", None)
        return False

    def enter(_e):
        if box.fill != hover:
            box.set_style(fill=hover)
            if on_hover:
                on_hover(True)

    def leave(_e):
        try:
            w = box.winfo_containing(*box.winfo_pointerxy())
        except (KeyError, tk.TclError):
            w = None
        if not inside(w) and box.fill != normal:
            box.set_style(fill=normal)
            if on_hover:
                on_hover(False)

    def skip(p):
        while p is not None and p is not box:
            if isinstance(p, Button):
                return True
            p = p.master
        return False

    for p in [box] + list(_descendants(box)):
        if skip(p):
            continue
        p.bind("<Enter>", enter, add="+")
        p.bind("<Leave>", leave, add="+")
        p.bind("<Button-1>", lambda e: command(), add="+")
        try:
            p.config(cursor="hand2")
        except tk.TclError:
            pass


class Button(tk.Canvas):
    KINDS = {
        "primary": (ACCENT, ACCENT_2, "#9184FF", "#6992FF", "#FFFFFF", None),
        "ghost": (CARD_ALT, None, CARD_HI, None, TEXT, BORDER),
        "subtle": (None, None, CARD_ALT, None, MUTED, None),
        "danger": ("#3A1426", None, "#4E1A31", None, "#FDA4AF", "#5A1E36"),
        "success": ("#0E3324", None, "#134530", None, "#86EFAC", "#1A5B3D"),
    }
    SIZES = {"sm": (30, 11, 9), "md": (38, 15, 10), "lg": (48, 20, 11)}

    def __init__(self, parent, text="", command=None, kind="primary", icon=None, size="md",
                 width=None, fill_x=False, bg=None, badge=None):
        self.h, self.padx, fs = self.SIZES[size]
        self.size = size
        self.fnt = font(fs, "semi")
        self.text, self.icon, self.kind, self.command = text, icon, kind, command
        self.fixed_w, self.fill_x, self.badge = width, fill_x, badge
        self.enabled, self.hover, self.pressed = True, False, False
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, height=self.h, width=self._natural_w(), bg=self._bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda e: self._render())
        self._render()

    def _natural_w(self):
        if self.fixed_w:
            return self.fixed_w
        if not self.text:
            return self.h
        return measure(self.text, self.fnt) + (24 if self.icon else 0) + 2 * self.padx

    def _set(self, **kw):
        changed = any(getattr(self, k) != v for k, v in kw.items())
        for k, v in kw.items():
            setattr(self, k, v)
        if changed:
            self._render()

    def _release(self, e):
        fire = self.pressed and self.enabled and 0 <= e.x < self.winfo_width() and 0 <= e.y < self.h
        self._set(pressed=False)
        if fire and self.command:
            self.command()

    def _render(self):
        w = self.winfo_width() if self.fill_x and self.winfo_width() > 1 else int(self["width"])
        fill, fill2, hov, hov2, fg, border = self.KINDS[self.kind]
        fill = fill or self._bg
        if self.enabled and (self.hover or self.pressed):
            fill, fill2 = hov, hov2
        if self.enabled and self.pressed:
            fill = mix(fill, "#000000", .12)
            fill2 = mix(fill2, "#000000", .12) if fill2 else None
        if not self.enabled:
            fill = mix(fill, self._bg, .55)
            fill2 = mix(fill2, self._bg, .55) if fill2 else None
            border = mix(border, self._bg, .5) if border else None
            fg = SUBTLE
        img = round_image(w, self.h, 8 if self.size == "sm" else 10, fill, self._bg, fill2, border)
        self.delete("all")
        self.create_image(0, 0, image=img, anchor="nw")
        y = self.h / 2 + (1 if self.pressed else 0)
        tw = measure(self.text, self.fnt) if self.text else 0
        iw = 16 if self.icon else 0
        gap = 8 if self.icon and self.text else 0
        x = (w - (tw + iw + gap)) / 2
        if self.icon:
            draw_icon(self, self.icon, x + iw / 2, y, 13 if self.size == "sm" else 15, fg, 1.8)
        if self.text:
            self.create_text(x + iw + gap, y, text=self.text, anchor="w", fill=fg, font=self.fnt)
        if self.badge:
            t = str(self.badge)
            bw = max(16, measure(t, font(8, "bold")) + 8)
            self.create_image(w - bw + 3, -1, image=round_image(bw, 16, 8, BAD, self._bg), anchor="nw")
            self.create_text(w - bw / 2 + 3, 7, text=t, fill="#FFFFFF", font=font(8, "bold"))

    def set_enabled(self, on):
        self.enabled = on
        self.config(cursor="hand2" if on else "arrow")
        self._render()

    def set_text(self, text):
        self.text = text
        if not self.fill_x:
            self.config(width=self._natural_w())
        self._render()

    def set_badge(self, n):
        self.badge = n or None
        self._render()

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render()


class IconBadge(tk.Canvas):

    def __init__(self, parent, icon=None, color=ACCENT, size=36, text=None, bg=None, solid=False):
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, width=size, height=size, bg=self._bg, highlightthickness=0, bd=0)
        self.icon, self.color, self.size, self.text, self.solid = icon, color, size, text, solid
        self._render()

    def _render(self):
        s = self.size
        self.delete("all")
        if self.solid:
            img = round_image(s, s, int(s * .3), mix(self.color, "#000000", .1), self._bg, fill2=self.color)
            fg = "#FFFFFF"
        else:
            img = round_image(s, s, int(s * .3), mix(self._bg, self.color, .16), self._bg,
                              border=mix(self._bg, self.color, .28))
            fg = mix(self.color, "#FFFFFF", .15)
        self.create_image(0, 0, image=img, anchor="nw")
        if self.icon:
            draw_icon(self, self.icon, s / 2, s / 2, s * .44, fg, 1.8 if s < 40 else 2.2)
        elif self.text:
            self.create_text(s / 2, s / 2, text=self.text, fill=fg, font=font(int(s * .36), "bold"))

    def set(self, color=None, icon=None, text=None):
        self.color = color or self.color
        self.icon = icon if icon is not None else self.icon
        self.text = text if text is not None else self.text
        self._render()

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render()


class Avatar(tk.Canvas):
    def __init__(self, parent, name, size=36, bg=None):
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, width=size, height=size, bg=self._bg, highlightthickness=0, bd=0)
        self.name, self.size = name, size
        self._render()

    def _render(self):
        self.delete("all")
        draw_avatar(self, self.size / 2, self.size / 2, self.size, self.name, self._bg)

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render()


def draw_avatar(c, x, y, d, name, bg, tags=()):
    d = int(d) // 2 * 2
    col = avatar_color(name)
    img = round_image(d, d, d // 2, mix(col, "#1B1F3B", .35), bg, fill2=col)
    c.create_image(x, y, image=img, tags=tags)
    c.create_text(x, y, text=initials(name), fill="#FFFFFF", font=font(max(8, int(d * .3)), "bold"), tags=tags)


def draw_pill(c, x, y, text, color, bg, tags=(), anchor="w", dot=True, size=9):
    fnt = font(size, "semi")
    h = 22 if size <= 9 else 26
    pad = 10
    dw = 12 if dot else 0
    w = measure(text, fnt) + 2 * pad + dw
    if anchor == "e":
        x -= w
    elif anchor == "center":
        x -= w / 2
    x, y = int(x), int(y)
    fill = mix(bg, color, .15)
    draw_round(c, x, y - h // 2, x + w, y + h // 2, h // 2, fill, bg, mix(bg, color, .3), tags=tags)
    if dot:
        c.create_image(x + pad + 3, y, image=round_image(6, 6, 3, color, fill), tags=tags)
    c.create_text(x + pad + dw, y, text=text, anchor="w", fill=mix(color, "#FFFFFF", .3), font=fnt, tags=tags)
    return w


class Pill(tk.Canvas):
    def __init__(self, parent, text, color, bg=None, dot=True, size=9):
        self._bg = bg or parent_bg(parent)
        self.text, self.color, self.dot, self.sz = text, color, dot, size
        super().__init__(parent, height=26 if size <= 9 else 30, width=10, bg=self._bg,
                         highlightthickness=0, bd=0)
        self._render()

    def _render(self):
        self.delete("all")
        w = draw_pill(self, 0, int(self["height"]) // 2, self.text, self.color, self._bg, dot=self.dot, size=self.sz)
        self.config(width=w)

    def set(self, text, color):
        self.text, self.color = text, color
        self._render()

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render()


class ProgressBar(tk.Canvas):
    def __init__(self, parent, color=ACCENT, height=6, width=10, bg=None, track=TRACK):
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, height=height, width=width, bg=self._bg, highlightthickness=0, bd=0)
        self.color, self.frac, self.track = color, 0.0, track
        self.bind("<Configure>", lambda e: self._render())

    def _render(self, frac=None):
        frac = self.frac if frac is None else frac
        w, h = self.winfo_width(), int(self["height"])
        if w <= 1:
            w = int(self["width"])
        self.delete("all")
        draw_round(self, 0, 0, w, h, h // 2, self.track, self._bg)
        fw = w * clamp(frac)
        if fw >= 1:
            fw = max(fw, h)
            draw_round(self, 0, 0, fw, h, h // 2, self.color, self._bg,
                       bg_right=self._bg if fw >= w - 1 else self.track)

    def set(self, frac, color=None, animate_=True):
        old = self.frac
        self.frac, self.color = frac, color or self.color
        if animate_:
            animate(self, 650, lambda t: self._render(old + (frac - old) * t))
        else:
            self._render()

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render()


class Gauge(tk.Canvas):

    def __init__(self, parent, size=128, thick=12, bg=None, caption=None, value_font=None):
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, width=size, height=size, bg=self._bg, highlightthickness=0, bd=0)
        self.size, self.thick, self.caption = size, thick, caption
        self.value_font = value_font or font(int(size * .17), "bold")
        self.value, self.color = 0.0, GOOD
        self._render(0)

    def _render(self, v):
        self.delete("all")
        s = self.size
        col = health_color(v) if self.color == "auto" else self.color
        self.create_image(0, 0, anchor="nw", image=gauge_image(s, self.thick, int(round(v)), col, self._bg))
        dy = -6 if self.caption else 0
        self.create_text(s / 2, s / 2 + dy, text=f"{v:.0f}%", fill=TEXT, font=self.value_font)
        if self.caption:
            self.create_text(s / 2, s / 2 + s * .17, text=self.caption, fill=col, font=font(max(8, int(s * .075)), "semi"))

    def set(self, value, color="auto", caption=None, animate_=True):
        old = self.value
        self.value, self.color = value, color
        if caption is not None:
            self.caption = caption
        if animate_ and abs(value - old) > 1:
            animate(self, 520, lambda t: self._render(old + (value - old) * t))
        else:
            self._render(value)

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._render(self.value)


class Field(RoundBox):

    def __init__(self, parent, placeholder="", icon=None, var=None, show="", width=None, height=42,
                 bg=None, toggle_show=False, clearable=False, on_change=None, fill=INPUT, size=11):
        super().__init__(parent, fill=fill, border=BORDER, radius=10, pad=5, height=height,
                         width=width or 10, bg=bg)
        self.var = var or tk.StringVar()
        self.show_char, self.has_error, self.on_change = show, False, on_change
        f = self.inner
        if icon:
            self.icon_c = tk.Canvas(f, width=28, height=height - 10, bg=fill, highlightthickness=0)
            self.icon_c.pack(side="left", padx=(6, 0))
            self.icon_name = icon
            self._draw_icon(SUBTLE)
        self.right = tk.Frame(f, bg=fill)
        self.right.pack(side="right", padx=(0, 2))
        self.entry = tk.Entry(f, textvariable=self.var, show=show, bg=fill, fg=TEXT, font=font(size),
                              insertbackground=TEXT, relief="flat", bd=0, highlightthickness=0,
                              disabledbackground=fill, disabledforeground=MUTED,
                              selectbackground=mix(ACCENT, fill, .4), selectforeground="#FFFFFF")
        self.entry.pack(side="left", fill="x", expand=True, padx=(4 if icon else 10, 6))
        self.ph = tk.Label(f, text=placeholder, bg=fill, fg=SUBTLE, font=font(size), cursor="xterm")
        self.ph.bind("<Button-1>", lambda e: self.entry.focus_set())
        if toggle_show:
            self.eye = Button(self.right, icon="eye", kind="subtle", size="sm", command=self._toggle_show)
            self.eye.pack(side="right")
        self.clear_btn = Button(self.right, icon="x", kind="subtle", size="sm", command=lambda: self.set("")) \
            if clearable else None
        self.entry.bind("<FocusIn>", lambda e: self._focus(True), add="+")
        self.entry.bind("<FocusOut>", lambda e: self._focus(False), add="+")
        self.var.trace_add("write", lambda *a: self._changed())
        self.after_idle(self._changed)

    def _draw_icon(self, color):
        c = self.icon_c
        c.delete("all")
        draw_icon(c, self.icon_name, 14, int(c["height"]) / 2, 15, color, 1.8)

    def _changed(self):
        if not self.winfo_exists():
            return
        empty = not self.var.get()
        if empty:
            self.ph.place(in_=self.entry, x=0, rely=.5, anchor="w")
        else:
            self.ph.place_forget()
        if self.clear_btn:
            if empty:
                self.clear_btn.pack_forget()
            elif not self.clear_btn.winfo_ismapped():
                self.clear_btn.pack(side="right")
        if self.on_change:
            self.on_change()

    def _focus(self, on):
        if self.has_error and not on:
            return
        self.set_style(border=ACCENT if on else BORDER)
        if hasattr(self, "icon_c"):
            self._draw_icon(ACCENT if on else SUBTLE)

    def _toggle_show(self):
        hidden = self.entry.cget("show") != ""
        self.entry.config(show="" if hidden else self.show_char)
        self.eye.icon = "eye_off" if hidden else "eye"
        self.eye._render()

    def error(self, on=True):
        self.has_error = on
        self.set_style(border=BAD if on else (ACCENT if self.focus_get() is self.entry else BORDER))

    def get(self):
        return self.var.get()

    def set(self, value):
        self.var.set(value)

    def focus(self):
        self.entry.focus_set()


class Select(RoundBox):

    def __init__(self, parent, values, var, command=None, width=None, height=42, bg=None, disabled=False):
        super().__init__(parent, fill=INPUT, border=BORDER, radius=10, pad=5, height=height,
                         width=width or 10, bg=bg)
        self.values, self.var, self.command, self.disabled = list(values), var, command, disabled
        f = self.inner
        self.label = tk.Label(f, textvariable=var, bg=INPUT, fg=MUTED if disabled else TEXT, font=font(11),
                              anchor="w")
        self.label.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.chev = tk.Canvas(f, width=24, height=height - 10, bg=INPUT, highlightthickness=0)
        self.chev.pack(side="right", padx=(0, 6))
        draw_icon(self.chev, "chev_down", 12, (height - 10) / 2, 12, SUBTLE if disabled else MUTED, 1.8)
        if not disabled:
            for w in (self, f, self.label, self.chev):
                w.bind("<Button-1>", lambda e: self.open())
                w.config(cursor="hand2")
        self.popup = None

    def open(self):
        if self.popup:
            return self.close()
        prev_grab = self.grab_current()
        top = self.popup = tk.Toplevel(self)
        top.overrideredirect(True)
        top.configure(bg=BORDER_HI)
        holder = tk.Frame(top, bg=PANEL)
        holder.pack(fill="both", expand=True, padx=1, pady=1)
        row_h = 34
        if len(self.values) > 8:
            sf = ScrollFrame(holder, bg=PANEL)
            sf.pack(fill="both", expand=True, pady=4)
            body, height = sf.inner, 8 * row_h + 8
        else:
            body = tk.Frame(holder, bg=PANEL)
            body.pack(fill="both", expand=True, pady=4)
            height = len(self.values) * row_h + 10
        for v in self.values:
            on = v == self.var.get()
            row = tk.Frame(body, bg=PANEL, height=row_h, cursor="hand2")
            row.pack(fill="x", padx=4)
            row.pack_propagate(False)
            lab = tk.Label(row, text=v, bg=PANEL, fg=TEXT if on else MUTED, font=font(10, "semi" if on else "normal"),
                           anchor="w", cursor="hand2")
            lab.pack(side="left", fill="x", expand=True, padx=10)
            if on:
                ck = tk.Canvas(row, width=20, height=row_h, bg=PANEL, highlightthickness=0)
                ck.pack(side="right", padx=6)
                draw_icon(ck, "check", 10, row_h / 2, 12, ACCENT, 2)
            for w in row.winfo_children() + [row]:
                w.bind("<Enter>", lambda e, r=row: recolor(r, PANEL, CARD_ALT) or r.config(bg=CARD_ALT))
                w.bind("<Leave>", lambda e, r=row: recolor(r, CARD_ALT, PANEL) or r.config(bg=PANEL))
                w.bind("<Button-1>", lambda e, v=v: self._choose(v))
        self.update_idletasks()
        x, y = self.winfo_rootx(), self.winfo_rooty() + self.winfo_height() + 4
        top.geometry(f"{self.winfo_width()}x{height}+{x}+{y}")
        self._prev_grab = prev_grab
        top.bind("<Escape>", lambda e: self.close())
        top.bind("<Button-1>", self._maybe_close, add="+")
        top.after(10, lambda: (top.winfo_exists() and (top.grab_set(), top.focus_set())))

    def _maybe_close(self, e):
        top = self.popup
        if top and not (top.winfo_rootx() <= e.x_root < top.winfo_rootx() + top.winfo_width()
                        and top.winfo_rooty() <= e.y_root < top.winfo_rooty() + top.winfo_height()):
            self.close()

    def _choose(self, v):
        self.var.set(v)
        self.close()
        if self.command:
            self.command(v)
        return "break"

    def close(self):
        if self.popup:
            try:
                self.popup.grab_release()
                self.popup.destroy()
            except tk.TclError:
                pass
            self.popup = None
            if self._prev_grab is not None:
                try:
                    self._prev_grab.grab_set()
                except tk.TclError:
                    pass


class Segmented(tk.Canvas):

    def __init__(self, parent, options, value=None, command=None, height=38, bg=None, fill=CARD, size=10):
        self._bg = bg or parent_bg(parent)
        self.options, self.command, self.fill, self.h = list(options), command, fill, height
        self.fnt = font(size, "semi")
        self.value = value if value is not None else self.options[0]
        self.hover = None
        self._layout()
        super().__init__(parent, width=self.W, height=height, bg=self._bg, highlightthickness=0, bd=0,
                         cursor="hand2")
        i = self.options.index(self.value)
        self.px, self.pw = self.xs[i], self.ws[i]
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._hover(None))
        self._render()

    def _layout(self):
        self.ws = [measure(str(o), self.fnt) + 28 for o in self.options]
        self.xs, x = [], 4
        for w in self.ws:
            self.xs.append(x)
            x += w
        self.W = x + 4

    def _render(self):
        self.delete("all")
        draw_round(self, 0, 0, self.W, self.h, 10, self.fill, self._bg, BORDER)
        draw_round(self, self.px, 4, self.px + self.pw, self.h - 4, 8, CARD_HI, self.fill, BORDER_HI)
        for o, x, w in zip(self.options, self.xs, self.ws):
            on = o == self.value
            col = TEXT if on or o == self.hover else MUTED
            self.create_text(x + w / 2, self.h / 2, text=str(o), fill=col, font=self.fnt)

    def _index_at(self, x):
        for i, (sx, w) in enumerate(zip(self.xs, self.ws)):
            if sx <= x < sx + w:
                return i
        return None

    def _motion(self, e):
        i = self._index_at(e.x)
        self._hover(self.options[i] if i is not None else None)

    def _hover(self, o):
        if o != self.hover:
            self.hover = o
            self._render()

    def _click(self, e):
        i = self._index_at(e.x)
        if i is not None and self.options[i] != self.value:
            self.set(self.options[i])
            if self.command:
                self.command(self.value)

    def set(self, value, animate_=True):
        if value not in self.options:
            return
        self.value = value
        i = self.options.index(value)
        x0, w0, x1, w1 = self.px, self.pw, self.xs[i], self.ws[i]

        def step(t):
            self.px, self.pw = x0 + (x1 - x0) * t, w0 + (w1 - w0) * t
            self._render()
        if animate_:
            animate(self, 260, step, key="pill")
        else:
            step(1)

    def get(self):
        return self.value


class ChipBar(tk.Canvas):

    def __init__(self, parent, options, colors, value="All", command=None, counts=None, bg=None, height=34):
        self._bg = bg or parent_bg(parent)
        self.options, self.colors, self.value, self.command = list(options), colors, value, command
        self.counts, self.h, self.hover, self.disabled = counts or {}, height, None, False
        self.fnt, self.cfnt = font(10, "semi"), font(9)
        super().__init__(parent, height=height, width=10, bg=self._bg, highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Button-1>", self._click)
        self.bind("<Motion>", lambda e: self._set_hover(self._index_at(e.x)))
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self._render()

    def _chip_w(self, o):
        w = measure(o, self.fnt) + 28
        if o in self.colors:
            w += 14
        if o in self.counts:
            w += measure(str(self.counts[o]), self.cfnt) + 8
        return w

    def _render(self):
        self.delete("all")
        x = 0
        self.spans = []
        for i, o in enumerate(self.options):
            w = self._chip_w(o)
            col = self.colors.get(o, ACCENT)
            on, hot = o == self.value, i == self.hover and not self.disabled
            if on:
                fill, border, fg = mix(self._bg, col, .2), mix(self._bg, col, .55), TEXT
            elif hot:
                fill, border, fg = CARD_ALT, BORDER_HI, TEXT
            else:
                fill, border, fg = CARD, BORDER, MUTED
            if self.disabled and not on:
                fg = SUBTLE
            draw_round(self, x, 0, x + w, self.h, self.h // 2, fill, self._bg, border)
            tx = x + 14
            if o in self.colors:
                self.create_image(tx + 4, self.h / 2, image=round_image(8, 8, 4, col, fill))
                tx += 14
            self.create_text(tx, self.h / 2, text=o, anchor="w", fill=fg, font=self.fnt)
            if o in self.counts:
                self.create_text(tx + measure(o, self.fnt) + 7, self.h / 2, text=str(self.counts[o]), anchor="w",
                                 fill=mix(col, "#FFFFFF", .3) if on else SUBTLE, font=self.cfnt)
            self.spans.append((x, x + w))
            x += w + 8
        self.config(width=max(1, x - 8))

    def _index_at(self, x):
        return next((i for i, (a, b) in enumerate(self.spans) if a <= x < b), None)

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self._render()

    def _click(self, e):
        i = self._index_at(e.x)
        if i is not None and not self.disabled:
            self.set(self.options[i])
            if self.command:
                self.command(self.value)

    def set(self, value):
        self.value = value
        self._render()

    def set_counts(self, counts):
        self.counts = counts
        self._render()


class SlimScrollbar(tk.Canvas):

    def __init__(self, parent, command, bg=CARD, width=12):
        super().__init__(parent, width=width, bg=bg, highlightthickness=0, bd=0)
        self._bg, self.command, self.w = bg, command, width
        self.first, self.last = 0.0, 1.0
        self.hover = self.dragging = False
        self._grab = 0.0
        self.bind("<Configure>", lambda e: self._draw())
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<Button-1>", self._press)
        self.bind("<B1-Motion>", self._drag)
        self.bind("<ButtonRelease-1>", self._release)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self._draw()

    def _set_hover(self, on):
        self.hover = on
        self._draw()

    def _thumb(self):
        h = self.winfo_height()
        y0 = self.first * h
        y1 = max(self.last * h, y0 + 32)
        return y0, min(y1, h)

    def _draw(self):
        self.delete("all")
        if self.first <= 0.0 and self.last >= 1.0:
            return
        h, active = self.winfo_height(), self.hover or self.dragging
        bw = 8 if active else 6
        x0 = (self.w - bw) // 2
        if active:
            draw_round(self, x0, 4, x0 + bw, h - 4, bw // 2, mix(self._bg, BORDER, .7), self._bg)
        y0, y1 = self._thumb()
        color = ACCENT if self.dragging else "#5D6C9E" if self.hover else "#334070"
        draw_round(self, x0, y0 + 4, x0 + bw, max(y1 - 4, y0 + 4 + bw), bw // 2, color, self._bg)

    def _press(self, e):
        y0, y1 = self._thumb()
        h = max(self.winfo_height(), 1)
        if not (y0 <= e.y <= y1):
            span = self.last - self.first
            self.command("moveto", max(0.0, e.y / h - span / 2))
            y0, y1 = self._thumb()
        self.dragging = True
        self._grab = e.y - y0
        self._draw()

    def _drag(self, e):
        if self.dragging:
            h = max(self.winfo_height(), 1)
            self.command("moveto", max(0.0, (e.y - self._grab) / h))

    def _release(self, _e):
        self.dragging = False
        self._draw()


def smooth_scroll(canvas, delta_px):
    try:
        region = [float(v) for v in str(canvas.cget("scrollregion")).split()]
    except ValueError:
        return
    if len(region) != 4:
        return
    total = region[3] - region[1]
    view = canvas.winfo_height()
    if total <= view:
        return
    start = canvas.yview()[0] * total
    target = getattr(canvas, "_scroll_target", None)
    busy = getattr(canvas, "_scroll_busy", False)
    target = (target if busy and target is not None else start) + delta_px
    target = max(0.0, min(total - view, target))
    canvas._scroll_target, canvas._scroll_busy = target, True

    def step(t):
        canvas.yview_moveto((start + (target - start) * t) / total)

    animate(canvas, 180, step, done=lambda: setattr(canvas, "_scroll_busy", False), key="scroll")


class ScrollFrame(tk.Frame):

    def __init__(self, parent, bg=CARD):
        super().__init__(parent, bg=bg)
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0, bd=0)
        self.bar = SlimScrollbar(self, self.canvas.yview, bg=bg)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.inner = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(0, 0, window=self.inner, anchor="nw")
        self.bar.pack(side="right", fill="y", padx=(4, 0))
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=(0, 0, e.width, e.height)))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfig(self._win, width=e.width))

    def wheel_scroll(self, step):
        smooth_scroll(self.canvas, step * 70)

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()
        self.canvas.yview_moveto(0)


class Col:

    def __init__(self, key, label, width, stretch=0, get=None, draw=None, color=None, fnt=None, sortable=True):
        self.key, self.label, self.width, self.stretch = key, label, width, stretch
        self.get, self.draw, self.color, self.fnt, self.sortable = get, draw, color, fnt, sortable


class DataTable(tk.Frame):

    def __init__(self, parent, columns, row_h=46, on_select=None, on_open=None, on_sort=None,
                 iid=None, empty=("Nothing to show", ""), bg=CARD):
        super().__init__(parent, bg=bg)
        self.cols, self.row_h, self.bg = columns, row_h, bg
        self.on_select, self.on_open, self.on_sort, self.iid = on_select, on_open, on_sort, iid or id
        self.empty = empty
        self.items, self.hover, self.sel, self.head_hover = [], None, None, None
        self.sort_key, self.sort_rev = None, False
        self.head = tk.Canvas(self, height=40, bg=bg, highlightthickness=0, bd=0)
        self.head.pack(fill="x")
        body = tk.Frame(self, bg=bg)
        body.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(body, bg=bg, highlightthickness=0, bd=0, takefocus=1, yscrollincrement=1)
        self.bar = SlimScrollbar(body, self.canvas.yview, bg=bg)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.bar.pack(side="right", fill="y", pady=(2, 6))
        self.canvas.pack(side="left", fill="both", expand=True)
        self._W = 10
        self.canvas.bind("<Configure>", lambda e: self._redraw())
        self.head.bind("<Configure>", lambda e: self._draw_head())
        self.canvas.bind("<Motion>", self._motion)
        self.canvas.bind("<Leave>", lambda e: self._set_hover(None))
        self.canvas.bind("<Button-1>", self._click)
        self.canvas.bind("<Double-1>", lambda e: self.on_open and self.selected() and self.on_open(self.selected()))
        self.canvas.bind("<Up>", lambda e: self._move(-1))
        self.canvas.bind("<Down>", lambda e: self._move(1))
        self.canvas.bind("<Return>", lambda e: self.on_open and self.selected() and self.on_open(self.selected()))
        self.head.bind("<Motion>", self._head_motion)
        self.head.bind("<Leave>", lambda e: self._set_head_hover(None))
        self.head.bind("<Button-1>", self._head_click)

    def _layout(self, W):
        avail = W - 28
        fixed = sum(c.width for c in self.cols)
        extra = max(0, avail - fixed)
        weight = sum(c.stretch for c in self.cols) or 1
        out, x = [], 18
        for c in self.cols:
            w = c.width + (extra * c.stretch / weight if c.stretch else 0)
            out.append((c, x, w))
            x += w
        return out

    def _draw_head(self):
        h = self.head
        h.delete("all")
        W = h.winfo_width()
        for c, x, w in self._layout(W):
            on = c.key == self.sort_key
            col = TEXT if on or (c.key == self.head_hover and c.sortable) else SUBTLE
            label = c.label.upper() + ("  ↓" if on and self.sort_rev else "  ↑" if on else "")
            h.create_text(x, 21, text=label, anchor="w", fill=col, font=font(8, "bold"))
        h.create_rectangle(14, 39, W - 14, 40, fill=BORDER, outline="")

    def _head_col_at(self, x):
        for c, cx, w in self._layout(self.head.winfo_width()):
            if cx - 6 <= x < cx + w - 6:
                return c
        return None

    def _head_motion(self, e):
        c = self._head_col_at(e.x)
        self._set_head_hover(c.key if c and c.sortable else None)

    def _set_head_hover(self, key):
        if key != self.head_hover:
            self.head_hover = key
            self.head.config(cursor="hand2" if key else "")
            self._draw_head()

    def _head_click(self, e):
        c = self._head_col_at(e.x)
        if c and c.sortable and self.on_sort:
            self.on_sort(c.key)

    def set_rows(self, items, sort_key=None, reverse=False, keep_selection=True):
        sel_id = self.iid(self.items[self.sel]) if keep_selection and self.sel is not None \
            and self.sel < len(self.items) else None
        self.items, self.sort_key, self.sort_rev = list(items), sort_key, reverse
        self.sel = next((i for i, it in enumerate(self.items) if self.iid(it) == sel_id), None)
        self.hover = None
        self._draw_head()
        self._redraw()

    def selected(self):
        return self.items[self.sel] if self.sel is not None and self.sel < len(self.items) else None

    def select_id(self, iid, see=True, notify=True):
        idx = next((i for i, it in enumerate(self.items) if self.iid(it) == iid), None)
        self._select(idx, notify)
        if see and idx is not None:
            self.after_idle(lambda: self.see(idx))

    def clear_selection(self):
        self._select(None, notify=False)

    def see(self, i):
        total = len(self.items) * self.row_h
        view = self.canvas.winfo_height()
        if total <= view:
            return
        top = self.canvas.yview()[0] * total
        y0, y1 = i * self.row_h, (i + 1) * self.row_h
        if y0 < top:
            self.canvas.yview_moveto(y0 / total)
        elif y1 > top + view:
            self.canvas.yview_moveto((y1 - view) / total)

    def _redraw(self):
        c = self.canvas
        c.delete("all")
        self._W = W = max(c.winfo_width(), 10)
        if not self.items:
            cy = max(c.winfo_height(), 200) * .42
            draw_round(c, W / 2 - 30, cy - 60, W / 2 + 30, cy, 18, CARD_ALT, self.bg, BORDER)
            draw_icon(c, "search", W / 2, cy - 30, 22, MUTED, 2.2)
            c.create_text(W / 2, cy + 26, text=self.empty[0], fill=TEXT, font=font(12, "semi"))
            c.create_text(W / 2, cy + 50, text=self.empty[1], fill=SUBTLE, font=font(10))
            c.configure(scrollregion=(0, 0, W, 1))
            return
        self._cols = self._layout(W)
        for i in range(len(self.items)):
            self._draw_row(i)
        c.configure(scrollregion=(0, 0, W, len(self.items) * self.row_h))

    def _draw_row(self, i):
        if i is None or i >= len(self.items):
            return
        c, rh, W = self.canvas, self.row_h, self._W
        tag = f"row{i}"
        c.delete(tag)
        y0 = i * rh
        bg = self.bg
        if i == self.sel:
            bg = CARD_HI
            draw_round(c, 8, y0 + 3, W - 8, y0 + rh - 3, 10, bg, self.bg, mix(ACCENT, bg, .45), tags=tag)
            draw_round(c, 8, y0 + 13, 11, y0 + rh - 13, 1, ACCENT, bg, tags=tag)
        elif i == self.hover:
            bg = CARD_ALT
            draw_round(c, 8, y0 + 3, W - 8, y0 + rh - 3, 10, bg, self.bg, tags=tag)
        elif i + 1 != self.sel and i + 1 != self.hover and i < len(self.items) - 1:
            c.create_rectangle(18, y0 + rh - 1, W - 18, y0 + rh, fill=mix(BORDER, self.bg, .35), outline="",
                               tags=tag)
        item, ym = self.items[i], y0 + rh // 2
        for col, x, w in self._cols:
            if col.draw:
                col.draw(c, x, ym, w - 12, item, bg, tag)
            else:
                text = col.get(item) if col.get else ""
                fnt = col.fnt or font(10)
                color = col.color(item) if callable(col.color) else (col.color or TEXT)
                c.create_text(x, ym, text=truncate(text, fnt, w - 14), anchor="w", fill=color, font=fnt, tags=tag)

    def _row_at(self, y):
        i = int(self.canvas.canvasy(y) // self.row_h)
        return i if 0 <= i < len(self.items) else None

    def _motion(self, e):
        self._set_hover(self._row_at(e.y))

    def _set_hover(self, i):
        if i != self.hover:
            old, self.hover = self.hover, i
            self.canvas.config(cursor="hand2" if i is not None else "")
            for j in {old, i, (old or 0) - 1, (i or 0) - 1}:
                if j is not None and j >= 0:
                    self._draw_row(j)

    def _click(self, e):
        self.canvas.focus_set()
        i = self._row_at(e.y)
        if i is not None:
            self._select(i)

    def _select(self, i, notify=True):
        old, self.sel = self.sel, i
        for j in {old, i, (old or 0) - 1, (i or 0) - 1}:
            if j is not None and j >= 0:
                self._draw_row(j)
        if notify and self.on_select:
            self.on_select(self.selected())

    def _move(self, d):
        if not self.items:
            return
        i = 0 if self.sel is None else max(0, min(len(self.items) - 1, self.sel + d))
        self._select(i)
        self.see(i)
        return "break"

    def wheel_scroll(self, step):
        smooth_scroll(self.canvas, step * 80)


class Slider(tk.Canvas):

    def __init__(self, parent, variable, lo, hi, step, command=None, width=170, color=WARN, bg=None):
        self._bg = bg or parent_bg(parent)
        super().__init__(parent, width=width, height=24, bg=self._bg, highlightthickness=0, cursor="hand2")
        self.var, self.lo, self.hi, self.step, self.command, self.w = variable, lo, hi, step, command, width
        self.color = color
        self.bind("<Button-1>", self._drag)
        self.bind("<B1-Motion>", self._drag)
        variable.trace_add("write", lambda *a: self.winfo_exists() and self._draw())
        self._draw()

    def _x(self, value):
        return 10 + (value - self.lo) / (self.hi - self.lo) * (self.w - 20)

    def _draw(self):
        self.delete("all")
        x = self._x(self.var.get())
        draw_round(self, 10, 9, self.w - 10, 15, 3, TRACK, self._bg)
        draw_round(self, 10, 9, max(x, 16), 15, 3, self.color, self._bg, bg_right=TRACK)
        self.create_image(x, 12, image=round_image(18, 18, 9, "#FFFFFF", self._bg, border=self.color, bw=3))

    def _drag(self, event):
        frac = min(1, max(0, (event.x - 10) / (self.w - 20)))
        value = round((self.lo + frac * (self.hi - self.lo)) / self.step) * self.step
        if value != self.var.get():
            self.var.set(value)
            if self.command:
                self.command()

    def set_bg(self, color):
        self._bg = color
        self.config(bg=color)
        self._draw()


class DonutChart(tk.Canvas):

    def __init__(self, parent, size=180, thick=22, on_click=None, bg=CARD):
        super().__init__(parent, width=size, height=size, bg=bg, highlightthickness=0)
        self._bg, self.size, self.thick, self.on_click = bg, size, thick, on_click
        self.data, self.colors, self.hover, self.spans = {}, {}, None, []
        self.center_value = self.center_label = ""
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<Button-1>", lambda e: self.hover and self.on_click and self.on_click(self.hover))

    def draw(self, data, colors, center_value, center_label):
        self.data, self.colors = data, colors
        self.center_value, self.center_label = center_value, center_label
        self._render()

    def _render(self):
        self.delete("all")
        total = sum(self.data.values()) or 1
        nonzero = [k for k, v in self.data.items() if v]
        gap = 2.2 if len(nonzero) > 1 else 0
        segs, self.spans, start = [], [], 0.0
        for k, v in self.data.items():
            if not v:
                continue
            span = v / total * 360
            col = self.colors[k]
            if self.hover and k != self.hover:
                col = mix(col, self._bg, .55)
            segs.append((round(start + gap / 2, 1), round(max(span - gap, .5), 1), col, 5 if k == self.hover else 0))
            self.spans.append((start, start + span, k))
            start += span
        img = ring_image(self.size, self._bg, self.size / 2 - 8, self.thick, segs)
        self.create_image(0, 0, image=img, anchor="nw")
        c = self.size / 2
        if self.hover:
            v = self.data[self.hover]
            self.create_text(c, c - 14, text=str(v), fill=self.colors[self.hover], font=font(24, "bold"))
            self.create_text(c, c + 12, text=self.hover, fill=TEXT, font=font(10, "semi"))
            self.create_text(c, c + 29, text=f"{v / total * 100:.0f}% · click to view", fill=SUBTLE, font=font(8))
        else:
            self.create_text(c, c - 8, text=self.center_value, fill=TEXT, font=font(26, "bold"))
            self.create_text(c, c + 20, text=self.center_label, fill=SUBTLE, font=font(9))

    def _motion(self, e):
        c = self.size / 2
        dx, dy = e.x - c, e.y - c
        d = math.hypot(dx, dy)
        key = None
        if c - 8 - self.thick - 4 <= d <= c:
            a = math.degrees(math.atan2(dx, -dy)) % 360
            key = next((k for s, en, k in self.spans if s <= a < en), None)
        self._set_hover(key)

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.config(cursor="hand2" if key else "")
            self._render()


class BarChart(tk.Canvas):

    def __init__(self, parent, height=220, suffix="", max_value=None, on_click=None, tooltip=None, bg=CARD):
        super().__init__(parent, height=height, bg=bg, highlightthickness=0)
        self._bg = bg
        self.data, self.colors, self.suffix, self.max_value = {}, {}, suffix, max_value
        self.on_click, self.tooltip = on_click, tooltip
        self.hover, self.selected, self.grow = None, None, 1.0
        self.bind("<Configure>", lambda e: self._render())
        self.bind("<Motion>", self._motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<Button-1>", lambda e: self.hover and self.on_click and self.on_click(self.hover))

    def draw(self, data, colors, selected=None, animate_=False):
        self.data, self.colors, self.selected = data, colors, selected
        if animate_:
            animate(self, 700, lambda t: (setattr(self, "grow", t), self._render()), key="grow")
        else:
            self._render()

    def _row_h(self):
        return int(self["height"]) / max(len(self.data), 1)

    def _render(self):
        self.delete("all")
        if not self.data:
            return
        w = self.winfo_width()
        label_w, value_w = 96, 52
        bar_area = max(40, w - label_w - value_w - 8)
        row_h = self._row_h()
        top = max(self.data.values()) if self.max_value is None else self.max_value
        for i, (key, value) in enumerate(self.data.items()):
            y = int(i * row_h + row_h / 2)
            dim = self.selected is not None and key != self.selected
            hot = key == self.hover
            bg = self._bg
            if hot or key == self.selected:
                bg = CARD_ALT
                draw_round(self, 0, y - row_h / 2 + 3, w, y + row_h / 2 - 3, 10, bg, self._bg)
            self.create_text(label_w - 12, y, text=key, anchor="e", font=font(10, "semi" if hot else "normal"),
                             fill=TEXT if hot or key == self.selected else MUTED)
            bh = 10 if not hot else 12
            draw_round(self, label_w, y - bh // 2, label_w + bar_area, y + bh // 2, bh // 2, TRACK, bg)
            length = bar_area * (value / top if top else 0) * self.grow
            color = self.colors.get(key, ACCENT)
            if dim:
                color = mix(color, self._bg, .6)
            elif hot:
                color = mix(color, "#FFFFFF", .18)
            if length > 1:
                length = max(length, bh)
                draw_round(self, label_w, y - bh // 2, label_w + length, y + bh // 2, bh // 2, color, bg,
                           bg_right=bg if length >= bar_area - 1 else TRACK)
            self.create_text(label_w + bar_area + 10, y, text=f"{value * self.grow:.0f}{self.suffix}", anchor="w",
                             fill=SUBTLE if dim else TEXT, font=font(10, "bold"))
        if self.hover and self.tooltip:
            i = list(self.data).index(self.hover)
            y = i * row_h + row_h / 2
            text = self.tooltip(self.hover)
            fnt = font(9)
            tw = measure(text, fnt)
            ty = y + 20 if i < len(self.data) - 1 else y - 46
            x0 = label_w
            draw_round(self, x0, ty, x0 + tw + 24, ty + 28, 8, PANEL, CARD_ALT if i < len(self.data) - 1 else self._bg,
                       BORDER_HI)
            self.create_text(x0 + 12, ty + 14, text=text, anchor="w", fill=TEXT, font=fnt)

    def _motion(self, e):
        i = int(e.y // self._row_h())
        keys = list(self.data)
        self._set_hover(keys[i] if 0 <= i < len(keys) else None)

    def _set_hover(self, key):
        if key != self.hover:
            self.hover = key
            self.config(cursor="hand2" if key else "")
            self._render()


def dark_titlebar(win):
    if sys.platform != "win32":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id())
        on = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), ctypes.sizeof(on)) == 0:
                break
        r, g, b = _rgb(BG)
        colour = ctypes.c_int(r | g << 8 | b << 16)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colour), ctypes.sizeof(colour))
    except Exception:
        pass


def fade_in(win, duration=220):
    try:
        win.attributes("-alpha", 0.0)
        animate(win, duration, lambda t: win.attributes("-alpha", t), key="fade")
    except tk.TclError:
        pass


class Toaster:
    KINDS = {"success": (GOOD, "check"), "error": (BAD, "x"), "info": (INFO, "info"), "warn": (WARN, "alert")}

    def __init__(self, root):
        self.root, self.items = root, []

    def show(self, message, kind="success", title=None):
        color, icon = self.KINDS.get(kind, self.KINDS["info"])
        title = title or {"success": "Done", "error": "Something went wrong", "info": "Heads up",
                          "warn": "Not allowed"}[kind]
        box = RoundBox(self.root, fill=PANEL, border=mix(color, PANEL, .55), radius=14, pad=14, fit=True,
                       width=360, bg=BG)
        row = tk.Frame(box.inner, bg=PANEL)
        row.pack(fill="x")
        IconBadge(row, icon, color, size=34).pack(side="left", anchor="n")
        txt = tk.Frame(row, bg=PANEL)
        txt.pack(side="left", fill="x", expand=True, padx=12)
        tk.Label(txt, text=title, bg=PANEL, fg=TEXT, font=font(10, "semi"), anchor="w").pack(fill="x")
        tk.Label(txt, text=message, bg=PANEL, fg=MUTED, font=font(9), anchor="w", justify="left",
                 wraplength=250).pack(fill="x")
        bar = ProgressBar(box.inner, color, height=3, bg=PANEL, track=mix(PANEL, BORDER, .6))
        bar.pack(fill="x", pady=(12, 0))
        bar.set(1.0, animate_=False)
        box.bind("<Button-1>", lambda e: self._dismiss(box))
        for w in _descendants(box):
            w.bind("<Button-1>", lambda e: self._dismiss(box), add="+")
        self.items.append(box)
        box.update_idletasks()
        self._layout(new=box)
        animate(bar, 3800, lambda t: bar._render(1 - t), done=lambda: self._dismiss(box), key="life",
                ease=lambda t: t)

    def _layout(self, new=None):
        y = -24
        for box in reversed(self.items):
            if not box.winfo_exists():
                continue
            h = box.winfo_reqheight()
            if box is new:
                box.place(relx=1.0, rely=1.0, x=420, y=y, anchor="se")
                box.raise_widget()
                animate(box, 380, lambda t, b=box, yy=y: b.place_configure(x=-24 + 444 * (1 - t), y=yy), key="slide")
            else:
                box.place_configure(y=y)
            y -= h + 10

    def _dismiss(self, box):
        if box not in self.items or not box.winfo_exists():
            return
        self.items.remove(box)
        animate(box, 260, lambda t: box.place_configure(x=-24 + 444 * t), done=lambda: (box.destroy(), self._layout()),
                key="slide", ease=lambda t: t * t)


def toast(root, message, kind="success", title=None):
    root = root.winfo_toplevel()
    while not hasattr(root, "toaster") and root.master is not None:
        root = root.master.winfo_toplevel()
    root.toaster.show(message, kind, title)


class Modal(tk.Toplevel):

    def __init__(self, master, title, subtitle="", icon="info", color=ACCENT, width=460):
        super().__init__(master)
        self.withdraw()
        self.master_win = master.winfo_toplevel()
        self.result = None
        self.title(title)
        self.configure(bg=PANEL)
        self.resizable(False, False)
        self.transient(self.master_win)
        self.body = tk.Frame(self, bg=PANEL, padx=28, pady=24)
        self.body.pack(fill="both", expand=True)
        tk.Frame(self.body, bg=PANEL, width=width - 56, height=0).pack()
        head = tk.Frame(self.body, bg=PANEL)
        head.pack(fill="x", pady=(0, 18))
        IconBadge(head, icon, color, size=44).pack(side="left", anchor="n")
        t = tk.Frame(head, bg=PANEL)
        t.pack(side="left", fill="x", expand=True, padx=14)
        tk.Label(t, text=title, bg=PANEL, fg=TEXT, font=font(15, "bold"), anchor="w").pack(fill="x")
        if subtitle:
            self.subtitle = tk.Label(t, text=subtitle, bg=PANEL, fg=MUTED, font=font(10), anchor="w",
                                     justify="left", wraplength=width - 140)
            self.subtitle.pack(fill="x")
        self.content = tk.Frame(self.body, bg=PANEL)
        self.content.pack(fill="both", expand=True)
        self.footer = tk.Frame(self.body, bg=PANEL)
        self.footer.pack(fill="x", side="bottom", pady=(22, 0))
        self.msg = tk.Label(self.footer, text="", bg=PANEL, fg=BAD, font=font(9, "semi"), anchor="w",
                            justify="left", wraplength=width - 300)
        self.msg.pack(side="left", fill="x", expand=True)
        self.bind("<Escape>", lambda e: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.after(1, self._present)

    def _present(self):
        self.update_idletasks()
        p = self.master_win
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + max(40, (p.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.deiconify()
        dark_titlebar(self)
        fade_in(self, 180)
        try:
            self.grab_set()
        except tk.TclError:
            self.after(50, lambda: self.winfo_exists() and self.grab_set())
        self.focus_force()
        self.on_shown()

    def on_shown(self):
        pass

    def add_buttons(self, ok_text, ok_command, kind="primary", icon=None, cancel_text="Cancel"):
        Button(self.footer, ok_text, ok_command, kind=kind, icon=icon, bg=PANEL).pack(side="right")
        if cancel_text:
            Button(self.footer, cancel_text, self.close, kind="ghost", bg=PANEL).pack(side="right", padx=(0, 10))
        self.bind("<Return>", lambda e: ok_command())

    def error(self, text):
        self.msg.config(text=text)
        x0 = self.winfo_x()
        animate(self, 360, lambda t: self.geometry(f"+{int(x0 + math.sin(t * 18) * 10 * (1 - t))}+{self.winfo_y()}"),
                key="shake", ease=lambda t: t)

    def close(self):
        try:
            self.grab_release()
        except tk.TclError:
            pass
        self.destroy()


def ask(master, title, message, ok="Confirm", kind="primary", icon="info", color=ACCENT, cancel="Cancel"):
    m = Modal(master, title, message, icon=icon, color=color, width=440)

    def yes():
        m.result = True
        m.close()
    m.add_buttons(ok, yes, kind=kind, cancel_text=cancel)
    m.wait_window()
    return bool(m.result)


def alert(master, title, message, kind="warn"):
    color, icon = {"warn": (WARN, "alert"), "error": (BAD, "x"), "info": (INFO, "info")}[kind]
    ask(master, title, message, ok="Got it", kind="ghost", icon=icon, color=color, cancel=None)


class LoginScreen(tk.Frame):
    HERO_BG = "#0B1031"

    def __init__(self, app):
        super().__init__(app, bg=BG)
        self.app, self.busy, self.t0 = app, False, time.perf_counter()
        self._tick_id = None

        self.hero = tk.Canvas(self, highlightthickness=0, bd=0, bg=self.HERO_BG)
        self.hero.pack(side="left", fill="both", expand=True)
        self.hero.bind("<Configure>", self._build_hero)
        self.stat_values = []

        right = tk.Frame(self, bg=BG, width=520)
        right.pack(side="right", fill="y")
        right.pack_propagate(False)
        self.form = form = tk.Frame(right, bg=BG)
        form.place(relx=.5, rely=.5, anchor="center")

        IconBadge(form, "spark", ACCENT, size=50, solid=True).pack(anchor="w")
        tk.Label(form, text="Welcome back", bg=BG, fg=TEXT, font=font(26, "bold")).pack(anchor="w", pady=(22, 2))
        tk.Label(form, text="Sign in to the Robotics Lab inventory", bg=BG, fg=MUTED,
                 font=font(11)).pack(anchor="w", pady=(0, 30))

        tk.Label(form, text="Username", bg=BG, fg=MUTED, font=font(9, "semi")).pack(anchor="w")
        self.user = Field(form, "first.last", icon="user", width=380, height=48, bg=BG,
                          on_change=lambda: self._clear_error())
        self.user.pack(pady=(6, 16))
        tk.Label(form, text="Password", bg=BG, fg=MUTED, font=font(9, "semi")).pack(anchor="w")
        self.pw = Field(form, "Your password", icon="lock", show="•", toggle_show=True, width=380, height=48,
                        bg=BG, on_change=lambda: self._clear_error())
        self.pw.pack(pady=(6, 0))

        self.note = tk.Label(form, text="", bg=BG, fg=BAD, font=font(9, "semi"), anchor="w")
        self.note.pack(fill="x", pady=(8, 0))
        self.btn = Button(form, "Sign in", self.do_login, size="lg", fill_x=True, bg=BG)
        self.btn.pack(fill="x", pady=(10, 20))

        hint = tk.Frame(form, bg=BG)
        hint.pack(anchor="w")
        ic = tk.Canvas(hint, width=18, height=18, bg=BG, highlightthickness=0)
        ic.pack(side="left")
        draw_icon(ic, "info", 9, 9, 13, SUBTLE, 1.5)
        tk.Label(hint, text="Use your lab username (first.last)", bg=BG, fg=SUBTLE,
                 font=font(9)).pack(side="left", padx=6)

        tk.Label(right, text="LabManager v3  ·  SQLite  ·  Tkinter", bg=BG, fg=mix(SUBTLE, BG, .35),
                 font=font(8)).place(relx=.5, rely=1.0, y=-22, anchor="s")

        self.user.entry.bind("<Return>", lambda e: self.pw.focus())
        self.pw.entry.bind("<Return>", lambda e: self.do_login())
        self.pw.entry.bind("<KeyPress>", self._caps, add="+")
        self.after(120, self.user.focus)

    def _glow(self, c, x, y, radius, color, strength, steps=36):
        for i in range(steps, 0, -1):
            r = radius * i / steps
            t = (1 - i / steps) ** 1.8 * strength
            c.create_oval(x - r, y - r, x + r, y + r, fill=mix(self.HERO_BG, color, t), outline="", tags="static")

    def _build_hero(self, e):
        c, w, h = self.hero, e.width, e.height
        c.delete("all")
        self.W, self.H = w, h
        m = min(w, h)
        self._glow(c, w * .72, h * .56, m * .56, "#4B3BD8", .55)
        self._glow(c, w * .02, h * .02, m * .34, "#0E7490", .5)
        for x in range(24, w, 32):
            for y in range(24, h, 32):
                c.create_rectangle(x, y, x + 2, y + 2, fill="#26306E", outline="", tags="static")

        c.create_image(56, 56, image=round_image(40, 40, 12, ACCENT, self.HERO_BG, fill2=CYAN), anchor="nw")
        draw_icon(c, "spark", 76, 76, 20, "#FFFFFF", 2.2)
        c.create_text(108, 66, text="LabManager", anchor="w", fill="#FFFFFF", font=font(15, "bold"))
        c.create_text(108, 87, text="ROBOTICS LAB", anchor="w", fill="#8FA0FF", font=font(8, "bold"))

        top = max(150, int(h * .24))
        c.create_text(56, top, text="Every robot, sensor", anchor="nw", fill="#FFFFFF", font=font(32, "bold"))
        c.create_text(56, top + 50, text="and tool — accounted for.", anchor="nw", fill="#9DB2FF",
                      font=font(32, "bold"))
        c.create_text(58, top + 116, anchor="nw", width=max(260, int(w * .44)), fill="#AAB6E6", font=font(12),
                      text="See who has what, how healthy every item is, and what needs "
                           "service next — in one place.")
        feats = ["Live health scoring for 6 asset types", "Role-based access for every team",
                 "Loan tracking with overdue alerts"]
        for i, f in enumerate(feats):
            y = top + 196 + i * 32
            c.create_image(68, y, image=round_image(22, 22, 11, "#173B44", self.HERO_BG))
            draw_icon(c, "check", 68, y, 11, "#5EEAD4", 2)
            c.create_text(90, y, text=f, anchor="w", fill="#D6DDFF", font=font(11))

        s = self.app.manager.stats()
        stats = [(s["total"], "", "assets tracked"), (len(self.app.manager.teams()), "", "teams"),
                 (len(self.app.manager.users()), "", "members"), (round(s["avg_health"]), "%", "average health")]
        self.stat_items = []
        for i, (num, suf, label) in enumerate(stats):
            x = 58 + i * 150
            if i:
                c.create_rectangle(x - 26, h - 120, x - 25, h - 72, fill="#2A3474", outline="")
            t = c.create_text(x, h - 104, text="0" + suf, anchor="w", fill="#FFFFFF", font=font(26, "bold"))
            c.create_text(x, h - 72, text=label, anchor="w", fill="#8FA0FF", font=font(10))
            self.stat_items.append((t, num, suf))
        animate(c, 1200, lambda k: [c.itemconfig(t, text=f"{round(n * k)}{suf}") for t, n, suf in self.stat_items],
                key="stats")

        self.base = (w * .73, h * .76)
        bx, by = self.base
        c.create_oval(bx - 120, by + 8, bx + 120, by + 40, fill=mix(self.HERO_BG, "#000000", .35), outline="")
        c.create_polygon(bx - 64, by + 24, bx + 64, by + 24, bx + 46, by - 6, bx - 46, by - 6,
                         fill="#232C78", outline="#3B46B0", width=2, smooth=False)
        self.scan = c.create_oval(0, 0, 0, 0, outline=CYAN, width=2)
        self.links = [c.create_line(0, 0, 0, 0, fill="#6D5DFC", width=w_, capstyle="round")
                      for w_ in (22, 18, 14)]
        self.shines = [c.create_line(0, 0, 0, 0, fill="#A59BFF", width=w_, capstyle="round") for w_ in (5, 4, 3)]
        self.fingers = [c.create_line(0, 0, 0, 0, fill="#E8ECFF", width=5, capstyle="round") for _ in range(2)]
        self.joints = []
        for r in (17, 15, 12):
            ring = c.create_oval(0, 0, 0, 0, fill="#0B1240", outline=CYAN, width=3)
            core = c.create_oval(0, 0, 0, 0, fill=CYAN, outline="")
            self.joints.append((ring, core, r))
        self.tele = [(c.create_text(0, 0, text="", anchor="w", fill="#7DD3FC", font=mono(9)),
                      c.create_oval(0, 0, 0, 0, fill=CYAN, outline="")) for _ in range(3)]
        rnd = random.Random(3)
        self.parts = []
        for _ in range(38):
            x, y, r = rnd.uniform(w * .45, w), rnd.uniform(0, h), rnd.uniform(1, 2.6)
            col = mix(self.HERO_BG, rnd.choice([CYAN, "#A78BFA", "#818CF8"]), rnd.uniform(.35, .8))
            self.parts.append([c.create_oval(x - r, y - r, x + r, y + r, fill=col, outline=""), x, y, r,
                               rnd.uniform(.2, .7), rnd.uniform(0, 6.28)])
        if self._tick_id is None:
            self._tick()

    def _tick(self):
        if not self.winfo_exists():
            return
        c, t = self.hero, time.perf_counter() - self.t0
        h = self.H
        L1, L2, L3 = h * .23, h * .19, h * .075
        bx, by = self.base
        th1 = math.radians(-24 + 10 * math.sin(t * .7))
        th2 = th1 + math.radians(78 + 16 * math.sin(t * .9 + 1))
        th3 = th2 + math.radians(40 + 22 * math.sin(t * 1.1 + 2))
        p0 = (bx, by - 4)
        p1 = (p0[0] + L1 * math.sin(th1), p0[1] - L1 * math.cos(th1))
        p2 = (p1[0] + L2 * math.sin(th2), p1[1] - L2 * math.cos(th2))
        p3 = (p2[0] + L3 * math.sin(th3), p2[1] - L3 * math.cos(th3))
        for item, shine, (a, b) in zip(self.links, self.shines, ((p0, p1), (p1, p2), (p2, p3))):
            c.coords(item, *a, *b)
            c.coords(shine, a[0] - 2, a[1] - 2, b[0] - 2, b[1] - 2)
        grip = math.radians(18 + 14 * (1 + math.sin(t * 1.6)) / 2)
        for i, sgn in enumerate((-1, 1)):
            ang = th3 + sgn * grip
            c.coords(self.fingers[i], *p3, p3[0] + 24 * math.sin(ang), p3[1] - 24 * math.cos(ang))
        for (ring, core, r), (x, y) in zip(self.joints, (p0, p1, p2)):
            c.coords(ring, x - r, y - r, x + r, y + r)
            c.coords(core, x - 4, y - 4, x + 4, y + 4)
        k = (t % 2.2) / 2.2
        rr = 10 + 50 * k
        c.coords(self.scan, p3[0] - rr, p3[1] - rr, p3[0] + rr, p3[1] + rr)
        c.itemconfig(self.scan, outline=mix(CYAN, self.HERO_BG, k ** .7))
        vals = [("J1", math.degrees(th1)), ("J2", math.degrees(th2 - th1)), ("J3", math.degrees(th3 - th2))]
        for (txt, dot), (x, y), (name, v) in zip(self.tele, (p0, p1, p2), vals):
            c.coords(txt, x + 30, y - 2)
            c.coords(dot, x + 22, y - 5, x + 26, y - 1)
            c.itemconfig(txt, text=f"{name}  {v:+6.1f}°")
        for p in self.parts:
            item, x, y, r, sp, ph = p
            y -= sp
            if y < -5:
                y = self.H + 5
            p[2] = y
            xx = x + math.sin(t * .8 + ph) * 8
            c.coords(item, xx - r, y - r, xx + r, y + r)
        self._tick_id = self.after(33, self._tick)

    def destroy(self):
        if self._tick_id:
            self.after_cancel(self._tick_id)
        super().destroy()

    def _caps(self, e):
        on = bool(e.state & 0x2)
        if not self.note.cget("fg") == BAD or not self.note.cget("text"):
            self.note.config(text="Caps Lock is on" if on else "", fg=WARN)

    def _clear_error(self):
        if self.note.cget("fg") == BAD and self.note.cget("text"):
            self.note.config(text="")
            self.user.error(False)
            self.pw.error(False)

    def _shake(self):
        animate(self.form, 420, lambda t: self.form.place_configure(x=math.sin(t * 20) * 12 * (1 - t)),
                key="shake", ease=lambda t: t)

    def do_login(self):
        if self.busy:
            return
        u, p = self.user.get().strip(), self.pw.get()
        if not u or not p:
            self.note.config(text="Enter your username and password", fg=BAD)
            (self.user if not u else self.pw).error(True)
            self._shake()
            return
        self.busy = True
        self.btn.set_text("Signing in…")
        self.btn.set_enabled(False)
        self.after(420, lambda: self._finish(u, p))

    def _finish(self, u, p):
        user = self.app.manager.login(u, p)
        if user:
            self.app.show_main(user)
            return
        self.busy = False
        self.btn.set_text("Sign in")
        self.btn.set_enabled(True)
        self.pw.set("")
        self.note.config(text="Wrong username or password", fg=BAD)
        self.user.error(True)
        self.pw.error(True)
        self.pw.focus()
        self._shake()


def money(v):
    return f"EGP {v / 1e6:.2f}M" if v >= 1e6 else f"EGP {v / 1e3:.0f}K" if v >= 1e4 else f"EGP {v:,.0f}"


def greeting():
    h = datetime.now().hour
    return "Good morning" if h < 12 else "Good afternoon" if h < 18 else "Good evening"


class Page(tk.Frame):
    TITLE, SUBTITLE, EYEBROW = "", "", ""

    def __init__(self, shell):
        super().__init__(shell.content, bg=BG)
        self.shell, self.app, self.manager, self.user = shell, shell.app, shell.app.manager, shell.user
        head = tk.Frame(self, bg=BG)
        head.pack(fill="x", padx=32, pady=(24, 18))
        left = tk.Frame(head, bg=BG)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=self.EYEBROW, bg=BG, fg="#9D93FF", font=font(8, "bold")).pack(anchor="w")
        self.title_lbl = tk.Label(left, text=self.TITLE, bg=BG, fg=TEXT, font=font(22, "bold"))
        self.title_lbl.pack(anchor="w")
        self.sub_lbl = tk.Label(left, text=self.SUBTITLE, bg=BG, fg=MUTED, font=font(10))
        self.sub_lbl.pack(anchor="w")
        right = tk.Frame(head, bg=BG)
        right.pack(side="right")
        self.tools = tk.Frame(right, bg=BG)
        self.tools.pack(side="left")
        shell.build_global_tools(right)
        self.header = head

    def refresh(self):
        raise NotImplementedError

    def on_show(self):
        pass


class DashboardPage(Page):
    TITLE = "Dashboard"
    EYEBROW = "OVERVIEW"
    KPI_TARGETS = {
        "total": ("Assets", "All"), "available": ("Assets", "Available"), "borrowed": ("Loans", None),
        "overdue": ("Assets", "Overdue"), "attention": ("Attention", None),
    }

    def __init__(self, shell):
        super().__init__(shell)
        self.focus = "All"
        self.threshold = tk.IntVar(value=40)
        self.title_lbl.config(text=f"{greeting()}, {self.user.full_name.split()[0]}")

        self.filter_btn = Button(self.tools, "", lambda: self.set_focus("All"), kind="ghost", icon="x", bg=BG)
        Button(self.tools, icon="refresh", kind="ghost", command=self.reload, bg=BG).pack(side="left", padx=(0, 10))

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True, padx=32, pady=(0, 26))

        kpi_row = tk.Frame(body, bg=BG)
        kpi_row.pack(fill="x")
        self.kpis = {}
        for i, (key, label, icon, color) in enumerate((
                ("total", "Total assets", "layers", ACCENT), ("available", "Available now", "check_circle", GOOD),
                ("borrowed", "On loan", "loans", INFO), ("overdue", "Overdue", "alert", BAD),
                ("attention", "Need attention", "wrench", WARN))):
            kpi_row.columnconfigure(i, weight=1, uniform="kpi")
            self.kpis[key] = self._kpi_card(kpi_row, key, label, icon, color)
            self.kpis[key]["box"].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 14, 0))

        mid = tk.Frame(body, bg=BG)
        mid.pack(fill="x", pady=16)
        mid.columnconfigure(1, weight=1, uniform="mid")
        mid.columnconfigure(2, weight=1, uniform="mid")

        donut_box = RoundBox(mid, pad=18, width=300, height=324)
        donut_box.grid(row=0, column=0, sticky="nsew")
        d = donut_box.inner
        self.donut_title = self._card_title(d, "Status", "Hover a slice · click to open")
        self.donut = DonutChart(d, size=158, thick=20, on_click=self.open_status)
        self.donut.pack(pady=(4, 4))
        self.legend = tk.Frame(d, bg=CARD)
        self.legend.pack(fill="x")

        c1 = RoundBox(mid, pad=18, height=324)
        c1.grid(row=0, column=1, sticky="nsew", padx=16)
        self._card_title(c1.inner, "Assets per category", "Click a bar to filter the whole dashboard")
        self.count_chart = BarChart(c1.inner, height=212, on_click=self.toggle_focus, tooltip=self._count_tip)
        self.count_chart.pack(fill="x", pady=(10, 0))

        c2 = RoundBox(mid, pad=18, height=324)
        c2.grid(row=0, column=2, sticky="nsew")
        self._card_title(c2.inner, "Average health per category", "Each type computes health its own way")
        self.health_chart = BarChart(c2.inner, height=212, suffix="%", max_value=100, on_click=self.toggle_focus,
                                     tooltip=self._health_tip)
        self.health_chart.pack(fill="x", pady=(10, 0))

        bottom = tk.Frame(body, bg=BG)
        bottom.pack(fill="both", expand=True)
        bottom.columnconfigure(0, weight=3, uniform="bot")
        bottom.columnconfigure(1, weight=2, uniform="bot")
        bottom.rowconfigure(0, weight=1)

        att = RoundBox(bottom, pad=18)
        att.grid(row=0, column=0, sticky="nsew", padx=(0, 16))
        head = tk.Frame(att.inner, bg=CARD)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text="Needs attention", bg=CARD, fg=TEXT, font=font(13, "bold")).pack(side="left")
        self.att_count = Pill(head, "0", WARN, bg=CARD, dot=False)
        self.att_count.pack(side="left", padx=10)
        self.th_label = tk.Label(head, bg=CARD, fg=WARN, font=font(10, "bold"), width=4)
        self.th_label.pack(side="right")
        Slider(head, self.threshold, 10, 90, 5, command=self._render_attention, width=150).pack(side="right", padx=6)
        tk.Label(head, text="health below", bg=CARD, fg=SUBTLE, font=font(9)).pack(side="right")
        self.att_scroll = ScrollFrame(att.inner)
        self.att_scroll.pack(fill="both", expand=True)

        od = RoundBox(bottom, pad=18)
        od.grid(row=0, column=1, sticky="nsew")
        head = tk.Frame(od.inner, bg=CARD)
        head.pack(fill="x", pady=(0, 10))
        tk.Label(head, text="Overdue returns", bg=CARD, fg=TEXT, font=font(13, "bold")).pack(side="left")
        self.od_count = Pill(head, "0", BAD, bg=CARD, dot=False)
        self.od_count.pack(side="left", padx=10)
        self.od_scroll = ScrollFrame(od.inner)
        self.od_scroll.pack(fill="both", expand=True)

    @staticmethod
    def _card_title(parent, title, sub):
        lbl = tk.Label(parent, text=title, bg=CARD, fg=TEXT, font=font(13, "bold"))
        lbl.pack(anchor="w")
        tk.Label(parent, text=sub, bg=CARD, fg=SUBTLE, font=font(9)).pack(anchor="w")
        return lbl

    def _kpi_card(self, parent, key, label, icon, color):
        box = RoundBox(parent, pad=16, fit=True)
        f = box.inner
        top = tk.Frame(f, bg=CARD)
        top.pack(fill="x")
        IconBadge(top, icon, color, size=40).pack(side="left")
        txt = tk.Frame(top, bg=CARD)
        txt.pack(side="left", padx=12)
        tk.Label(txt, text=label, bg=CARD, fg=MUTED, font=font(9, "semi")).pack(anchor="w")
        value = tk.Label(txt, text="0", bg=CARD, fg=TEXT, font=font(22, "bold"))
        value.pack(anchor="w")
        arrow = tk.Canvas(top, width=20, height=20, bg=CARD, highlightthickness=0)
        arrow.pack(side="right", anchor="n")

        def paint(hot=False):
            arrow.delete("all")
            draw_icon(arrow, "arrow_up_right", 10, 10, 13, color if hot else SUBTLE, 1.8)
        paint()
        sub = tk.Label(f, text="", bg=CARD, fg=SUBTLE, font=font(9), anchor="w")
        sub.pack(fill="x", pady=(8, 6))
        bar = ProgressBar(f, color, height=5)
        bar.pack(fill="x")
        make_clickable(box, lambda: self.open_kpi(key), on_hover=paint)
        return {"box": box, "value": value, "sub": sub, "bar": bar, "n": 0}

    def toggle_focus(self, category):
        self.set_focus("All" if self.focus == category else category)

    def set_focus(self, category):
        self.focus = category
        self.refresh(animate_=True)

    def reload(self):
        self.refresh(animate_=True)
        toast(self.app, "Dashboard data refreshed", "info", "Refreshed")

    def open_kpi(self, key):
        target, status = self.KPI_TARGETS[key]
        if target == "Loans":
            self.shell.show("Loans")
        elif target == "Attention":
            self.shell.open_assets(category=self.focus, sort="health")
        else:
            self.shell.open_assets(category=self.focus, status=status)

    def open_status(self, status):
        self.shell.open_assets(category=self.focus, status=status)

    def open_asset(self, asset):
        self.shell.open_assets(select_id=asset.asset_id)

    def mark_returned(self, asset):
        borrower = asset.borrower
        self.manager.return_asset(asset.asset_id)
        self.shell.refresh_all()
        toast(self.app, f"{asset.name} returned by {borrower}", "success", "Item returned")

    def _count_tip(self, cat):
        s = self.manager.stats(cat)
        return f"{s['available']} available · {s['borrowed']} on loan · {s['maintenance']} in maintenance"

    def _health_tip(self, cat):
        items = self.manager.items(cat)
        worst = min(items, key=lambda a: a.health()) if items else None
        return f"Weakest: {worst.name} ({worst.health():.0f}%)" if worst else "No items"

    def on_show(self):
        self.refresh(animate_=True)

    def refresh(self, animate_=False):
        m, f = self.manager, self.focus
        s = m.stats(f, self.threshold.get())
        scope = "inventory" if f == "All" else f.lower() + "s"
        total = max(s["total"], 1)
        cards = {
            "total": (f"Worth {money(s['value'])}", s["avg_health"] / 100),
            "available": (f"{s['available'] / total * 100:.0f}% of {scope}", s["available"] / total),
            "borrowed": (f"{s['overdue']} of them past due", s["borrowed"] / total),
            "overdue": ("Past their return date", s["overdue"] / max(s["borrowed"], 1)),
            "attention": (f"Health below {self.threshold.get()}%", s["attention"] / total),
        }
        for key, card in self.kpis.items():
            sub, frac = cards[key]
            card["sub"].config(text=sub)
            card["bar"].set(frac, animate_=animate_)
            old, new = (0 if animate_ else card["n"]), s[key]
            card["n"] = new
            if animate_:
                animate(card["value"], 800, lambda t, lbl=card["value"], n=new: lbl.config(text=f"{round(n * t)}"),
                        key="count")
            else:
                card["value"].config(text=str(new))

        overdue_all = len(m.overdue())
        att_all = len(m.needs_attention(below=self.threshold.get()))
        self.sub_lbl.config(text=f"{overdue_all} overdue returns  ·  {att_all} items need attention  ·  "
                                 f"{date.today():%A %d %B}")
        if f == "All":
            self.filter_btn.pack_forget()
        else:
            self.filter_btn.set_text(f"Filter: {f}")
            if not self.filter_btn.winfo_ismapped():
                self.filter_btn.pack(side="left", padx=(0, 10), before=self.tools.winfo_children()[1])

        breakdown = m.status_breakdown(f)
        self.donut_title.config(text="Status" if f == "All" else f"Status · {f}")
        self.donut.hover = None
        self.donut.draw(breakdown, STATUS_COLORS, str(s["total"]), "assets" if f == "All" else scope)
        for w in self.legend.winfo_children():
            w.destroy()
        for i, (k, v) in enumerate(breakdown.items()):
            box = RoundBox(self.legend, pad=5, radius=8, fit=True, border=None)
            box.grid(row=i // 2, column=i % 2, sticky="ew", padx=2, pady=1)
            row = box.inner
            tk.Canvas(row, width=10, height=10, bg=CARD, highlightthickness=0).pack(side="left")
            dot = row.winfo_children()[0]
            dot.create_image(5, 5, image=round_image(10, 10, 5, STATUS_COLORS[k], CARD))
            dot.set_bg = lambda c, d=dot, k=k: (d.config(bg=c), d.delete("all"),
                                                d.create_image(5, 5, image=round_image(10, 10, 5, STATUS_COLORS[k], c)))
            tk.Label(row, text=k, bg=CARD, fg=MUTED, font=font(9)).pack(side="left", padx=(6, 4))
            tk.Label(row, text=str(v), bg=CARD, fg=TEXT, font=font(9, "bold")).pack(side="right", padx=(0, 4))
            make_clickable(box, lambda k=k: self.open_status(k))
        self.legend.columnconfigure((0, 1), weight=1, uniform="lg")

        sel = None if f == "All" else f
        self.count_chart.draw(m.count_by_category(), CAT_COLORS, sel, animate_=animate_)
        avg = m.avg_health_by_category()
        self.health_chart.draw(avg, {k: health_color(v) for k, v in avg.items()}, sel, animate_=animate_)

        self._render_attention()
        self._render_overdue()

    def _list_row(self, parent):
        box = RoundBox(parent, pad=10, radius=12, fit=True, border=None)
        box.pack(fill="x", pady=1, padx=(0, 4))
        return box

    def _render_attention(self):
        self.att_scroll.clear()
        th = self.threshold.get()
        self.th_label.config(text=f"{th}%")
        items = self.manager.needs_attention(self.focus, th)
        k = self.kpis["attention"]
        k["value"].config(text=str(len(items)))
        k["sub"].config(text=f"Health below {th}%")
        k["bar"].set(len(items) / max(len(self.manager.items(self.focus)), 1), animate_=False)
        self.att_count.set(str(len(items)), WARN)
        if not items:
            self._empty(self.att_scroll.inner, "check_circle", GOOD, "Everything is above the threshold")
        for a in items:
            box = self._list_row(self.att_scroll.inner)
            row = box.inner
            col = CAT_COLORS[a.category()]
            IconBadge(row, text=a.category()[0], color=col, size=36).pack(side="left")
            info = tk.Frame(row, bg=CARD)
            info.pack(side="left", fill="x", expand=True, padx=12)
            line = tk.Frame(info, bg=CARD)
            line.pack(anchor="w")
            tk.Label(line, text=a.name, bg=CARD, fg=TEXT, font=font(10, "semi")).pack(side="left")
            tk.Label(line, text=a.asset_id, bg=CARD, fg=SUBTLE, font=mono(9)).pack(side="left", padx=8)
            tk.Label(info, text=a.health_reason(), bg=CARD, fg=SUBTLE, font=font(9)).pack(anchor="w")
            h = a.health()
            right = tk.Frame(row, bg=CARD)
            right.pack(side="right", padx=(0, 4))
            tk.Label(right, text=f"{h:.0f}%", bg=CARD, fg=health_color(h), font=font(12, "bold")).pack(anchor="e")
            pb = ProgressBar(right, health_color(h), height=4, width=64)
            pb.pack(anchor="e", pady=(2, 0))
            pb.set(h / 100, animate_=False)
            make_clickable(box, lambda a=a: self.open_asset(a))

    def _render_overdue(self):
        self.od_scroll.clear()
        overdue = self.manager.overdue(self.focus)
        self.od_count.set(str(len(overdue)), BAD)
        if not overdue:
            self._empty(self.od_scroll.inner, "check_circle", GOOD, "Nothing overdue — nice!")
        for a in overdue:
            days = (date.today() - a.due_date).days
            box = self._list_row(self.od_scroll.inner)
            row = box.inner
            Avatar(row, a.borrower, size=36).pack(side="left")
            Button(row, "Return", lambda a=a: self.mark_returned(a), kind="success", icon="check",
                   size="sm").pack(side="right", padx=(8, 2))
            Pill(row, f"{days}d late", BAD, bg=CARD).pack(side="right")
            info = tk.Frame(row, bg=CARD)
            info.pack(side="left", fill="x", expand=True, padx=12)
            tk.Label(info, text=a.borrower, bg=CARD, fg=TEXT, font=font(10, "semi"), anchor="w").pack(fill="x")
            tk.Label(info, text=truncate(a.name, font(9), 170), bg=CARD, fg=SUBTLE, font=font(9),
                     anchor="w").pack(fill="x")
            make_clickable(box, lambda a=a: self.open_asset(a))

    @staticmethod
    def _empty(parent, icon, color, text):
        f = tk.Frame(parent, bg=CARD)
        f.pack(fill="x", pady=20)
        IconBadge(f, icon, color, size=40).pack()
        tk.Label(f, text=text, bg=CARD, fg=MUTED, font=font(10)).pack(pady=(8, 0))


def _cell_health(c, x, y, w, a, bg, tag):
    h = a.health()
    col = health_color(h)
    draw_round(c, x, y - 3, x + 56, y + 3, 3, TRACK, bg, tags=tag)
    fw = max(6, 56 * h / 100)
    draw_round(c, x, y - 3, x + fw, y + 3, 3, col, bg, tags=tag, bg_right=bg if fw >= 55 else TRACK)
    c.create_text(x + 66, y, text=f"{h:.0f}%", anchor="w", fill=col if h < 40 else TEXT, font=font(10, "semi"),
                  tags=tag)


def _cell_category(c, x, y, w, a, bg, tag):
    col = CAT_COLORS[a.category()]
    c.create_image(x + 4, y, image=round_image(8, 8, 4, col, bg), tags=tag)
    c.create_text(x + 16, y, text=a.category(), anchor="w", fill=MUTED, font=font(10), tags=tag)


def _cell_status(c, x, y, w, a, bg, tag):
    s = a.display_status
    draw_pill(c, x, y, s, STATUS_COLORS[s], bg, tags=tag)


def _cell_name(c, x, y, w, a, bg, tag):
    fnt = font(10, "semi")
    c.create_text(x, y, text=truncate(a.name, fnt, w), anchor="w", fill=TEXT, font=fnt, tags=tag)


class AssetsPage(Page):
    TITLE = "Assets"
    EYEBROW = "INVENTORY"
    SUBTITLE = "Search, add, edit, borrow and service lab equipment"

    def __init__(self, shell):
        super().__init__(shell)
        self.selected_id = None
        self.sort_key, self.sort_reverse = "id", False
        self.category = "All"
        if self.user.can_manage():
            Button(self.tools, "New asset", self.add, icon="plus", bg=BG).pack(side="left", padx=(0, 12))

        chips = tk.Frame(self, bg=BG)
        chips.pack(fill="x", padx=32)
        self.chips = ChipBar(chips, ["All"] + list(ASSET_TYPES), CAT_COLORS, command=self.set_category, bg=BG)
        self.chips.pack(side="left")

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=32, pady=14)
        self.search = Field(bar, "Search by name, ID, location or borrower…", icon="search", width=380,
                            height=40, clearable=True, bg=BG, on_change=lambda: self.refresh())
        self.search.pack(side="left")
        self.status_seg = Segmented(bar, ["All"] + list(STATUS_COLORS), command=lambda v: self.refresh(), bg=BG)
        self.status_seg.pack(side="left", padx=12)
        self.count_label = tk.Label(bar, text="", bg=BG, fg=SUBTLE, font=font(10))
        self.count_label.pack(side="right")

        main = tk.Frame(self, bg=BG)
        main.pack(fill="both", expand=True, padx=32, pady=(0, 26))
        self.details = RoundBox(main, pad=22, width=344)
        self.details.pack(side="right", fill="y", padx=(16, 0))
        table_box = RoundBox(main, pad=8)
        table_box.pack(side="left", fill="both", expand=True)
        cols = [Col("health", "Health", 112, draw=_cell_health),
                Col("id", "ID", 84, get=lambda a: a.asset_id, fnt=mono(10), color=MUTED),
                Col("name", "Name", 180, stretch=1, draw=_cell_name),
                Col("type", "Category", 112, draw=_cell_category),
                Col("location", "Location", 100, get=lambda a: a.location, color=MUTED),
                Col("status", "Status", 142, draw=_cell_status)]
        self.table = DataTable(table_box.inner, cols, row_h=46, on_select=self._on_select, on_open=lambda a: self.edit(),
                               on_sort=self.sort_by, iid=lambda a: a.asset_id,
                               empty=("No assets match", "Try another search or clear the filters"))
        self.table.pack(fill="both", expand=True)
        self._build_details()

    def _build_details(self):
        d = self.details.inner
        self.d_empty = tk.Frame(d, bg=CARD)
        IconBadge(self.d_empty, "box", ACCENT, size=56).pack()
        tk.Label(self.d_empty, text="Select an asset", bg=CARD, fg=TEXT, font=font(13, "bold")).pack(pady=(14, 2))
        tk.Label(self.d_empty, text="Click a row to see its health, loan\nand service details.\n\n"
                                    "↑ ↓ to move  ·  Enter to edit", bg=CARD, fg=SUBTLE, font=font(9),
                 justify="center").pack()

        self.d_body = tk.Frame(d, bg=CARD)
        top = tk.Frame(self.d_body, bg=CARD)
        top.pack(fill="x")
        self.d_cat = Pill(top, "ROBOT", ACCENT, bg=CARD)
        self.d_cat.pack(side="left")
        self.d_status = Pill(top, "Available", GOOD, bg=CARD)
        self.d_status.pack(side="right")
        self.d_name = tk.Label(self.d_body, bg=CARD, fg=TEXT, font=font(16, "bold"), wraplength=296,
                               justify="left", anchor="w")
        self.d_name.pack(fill="x", pady=(14, 0))
        self.d_sub = tk.Label(self.d_body, bg=CARD, fg=SUBTLE, font=mono(10), anchor="w")
        self.d_sub.pack(fill="x")

        grow = tk.Frame(self.d_body, bg=CARD)
        grow.pack(fill="x", pady=(14, 8))
        self.d_gauge = Gauge(grow, size=104, thick=10, caption="")
        self.d_gauge.pack(side="left")
        g = tk.Frame(grow, bg=CARD)
        g.pack(side="left", fill="x", expand=True, padx=(14, 0))
        tk.Label(g, text="CONDITION", bg=CARD, fg=SUBTLE, font=font(8, "bold")).pack(anchor="w")
        self.d_hlabel = tk.Label(g, bg=CARD, font=font(14, "bold"))
        self.d_hlabel.pack(anchor="w")
        self.d_reason = tk.Label(g, bg=CARD, fg=MUTED, font=font(9), wraplength=170, justify="left")
        self.d_reason.pack(anchor="w", pady=(2, 0))

        tk.Frame(self.d_body, bg=BORDER, height=1).pack(fill="x", pady=(4, 8))
        self.d_info = tk.Frame(self.d_body, bg=CARD)
        self.d_info.pack(fill="x")
        self.d_loan = RoundBox(self.d_body, fill=CARD_ALT, border=BORDER, radius=12, pad=12, fit=True)

        actions = tk.Frame(self.d_body, bg=CARD)
        actions.pack(side="bottom", fill="x")
        self.b_borrow = Button(actions, "Borrow", self.borrow, icon="loans", fill_x=True)
        self.b_return = Button(actions, "Return", self.return_item, kind="success", icon="return", fill_x=True)
        self.b_maint = Button(actions, "Send to service", self.maintenance, kind="ghost", icon="wrench", fill_x=True)
        self.b_edit = Button(actions, "", self.edit, kind="ghost", icon="edit")
        self.b_delete = Button(actions, "", self.delete, kind="danger", icon="trash")
        self.b_borrow.grid(row=0, column=0, sticky="ew", padx=(0, 5), pady=4)
        self.b_return.grid(row=0, column=1, columnspan=3, sticky="ew", pady=4)
        self.b_maint.grid(row=1, column=0, columnspan=2, sticky="ew", padx=(0, 5), pady=4)
        self.b_edit.grid(row=1, column=2, padx=(0, 5), pady=4)
        self.b_delete.grid(row=1, column=3, pady=4)
        actions.columnconfigure((0, 1), weight=1)
        if not self.user.can_manage():
            for b in (self.b_maint, self.b_edit):
                b.set_enabled(False)
        if not self.user.can_delete():
            self.b_delete.set_enabled(False)

    def show_details(self, a):
        if a is None:
            self.d_body.pack_forget()
            self.d_empty.place(relx=.5, rely=.42, anchor="center")
            return
        self.d_empty.place_forget()
        self.d_body.pack(fill="both", expand=True)
        color = CAT_COLORS[a.category()]
        self.d_cat.set(a.category().upper(), color)
        self.d_status.set(a.display_status, STATUS_COLORS[a.display_status])
        self.d_name.config(text=a.name)
        self.d_sub.config(text=f"{a.asset_id}  ·  {a.location}")
        h = a.health()
        self.d_gauge.set(h, caption=a.health_label().upper())
        self.d_hlabel.config(text=f"{a.health_label()} condition", fg=health_color(h))
        self.d_reason.config(text=a.health_reason())

        for w in self.d_info.winfo_children():
            w.destroy()
        rows = [("Value", f"EGP {a.cost:,.0f}")]
        for label, value in a.extra_fields().items():
            rows.append((label, f"{value:.1f}".rstrip("0").rstrip(".") if isinstance(value, float) else str(value)))
        for i, (label, value) in enumerate(rows):
            tk.Label(self.d_info, text=label, bg=CARD, fg=SUBTLE, font=font(9)).grid(row=i, column=0, sticky="w",
                                                                                   pady=3)
            tk.Label(self.d_info, text=value, bg=CARD, fg=TEXT, font=font(10, "semi")).grid(row=i, column=1,
                                                                                          sticky="e", pady=3)
        self.d_info.columnconfigure(1, weight=1)

        for w in self.d_loan.inner.winfo_children():
            w.destroy()
        if a.borrower:
            self.d_loan.pack(fill="x", pady=(12, 0), after=self.d_info)
            f = self.d_loan.inner
            Avatar(f, a.borrower, size=36).pack(side="left")
            t = tk.Frame(f, bg=CARD_ALT)
            t.pack(side="left", padx=10, fill="x", expand=True)
            tk.Label(t, text=a.borrower, bg=CARD_ALT, fg=TEXT, font=font(10, "semi")).pack(anchor="w")
            days = (a.due_date - date.today()).days
            when = f"{-days} days overdue" if days < 0 else "due today" if days == 0 else f"{days} days left"
            tk.Label(t, text=f"Due {a.due_date:%d %b}  ·  {when}", bg=CARD_ALT,
                     fg=BAD if days < 0 else WARN if days <= 2 else MUTED, font=font(9)).pack(anchor="w")
        else:
            self.d_loan.pack_forget()

        self.b_borrow.set_enabled(a.status == "Available")
        borrower = self.manager.user_by_name(a.borrower) if a.borrower else None
        self.b_return.set_enabled(a.status == "Borrowed" and borrower is not None
                                  and self.user.can_lend_to(borrower))
        if self.user.can_manage():
            self.b_maint.set_text("Finish service" if a.status == "Maintenance" else "Send to service")
            self.b_maint.set_enabled(a.status != "Borrowed")

    def set_category(self, cat):
        self.category = cat
        self.chips.set(cat)
        self.refresh()

    def sort_by(self, key):
        self.sort_reverse = not self.sort_reverse if self.sort_key == key else False
        self.sort_key = key
        self.refresh()

    def refresh(self):
        if not hasattr(self, "table"):
            return
        items = self.manager.search(self.search.get(), self.category, self.status_seg.get())
        keys = {"id": lambda a: a.asset_id, "name": lambda a: a.name, "type": lambda a: a.category(),
                "location": lambda a: a.location, "status": lambda a: a.display_status,
                "health": lambda a: a.health()}
        items.sort(key=keys[self.sort_key], reverse=self.sort_reverse)
        self.table.set_rows(items, self.sort_key, self.sort_reverse)
        if self.selected_id:
            self.table.select_id(self.selected_id, see=False, notify=False)
        total = len(self.manager.all())
        self.count_label.config(text=f"{len(items)} of {total} assets")
        counts = {"All": total}
        counts.update(self.manager.count_by_category())
        self.chips.set_counts(counts)
        a = self.table.selected()
        self.selected_id = a.asset_id if a else None
        self.show_details(a)

    def _on_select(self, a):
        self.selected_id = a.asset_id if a else None
        self.show_details(a)

    def apply_filter(self, category="All", status="All", sort=None, select_id=None):
        self.search.set("")
        self.status_seg.set(status, animate_=False)
        if sort:
            self.sort_key, self.sort_reverse = sort, False
        if select_id:
            category, self.selected_id = "All", select_id
        self.set_category(category)
        if select_id:
            self.table.select_id(select_id, see=True, notify=True)

    def on_shortcut(self, name):
        if name == "find":
            self.search.focus()

    def current(self):
        return self.manager.get(self.selected_id) if self.selected_id else None

    def _run(self, action, success_msg, title="Done"):
        try:
            action()
        except ValueError as err:
            alert(self, "Not allowed", str(err))
            return
        self.shell.refresh_all()
        toast(self.app, success_msg, "success", title)

    def add(self):
        AssetDialog(self)

    def edit(self):
        a = self.current()
        if a and self.user.can_manage():
            AssetDialog(self, a)

    def delete(self):
        a = self.current()
        if a and self.user.can_delete() and ask(
                self, "Delete asset?", f"'{a.name}' ({a.asset_id}) will be removed from the inventory. "
                                       f"This cannot be undone.", ok="Delete", kind="danger", icon="trash", color=BAD):
            self.selected_id = None
            self._run(lambda: self.manager.delete(a.asset_id), f"{a.asset_id} · {a.name} was removed", "Asset deleted")

    def borrow(self):
        a = self.current()
        if a:
            BorrowDialog(self, a)

    def return_item(self):
        a = self.current()
        if a:
            self._run(lambda: self.manager.return_asset(a.asset_id), f"{a.name} is back in stock", "Item returned")

    def maintenance(self):
        a = self.current()
        if not a:
            return
        if a.status == "Maintenance":
            self._run(lambda: self.manager.finish_maintenance(a.asset_id),
                      f"{a.name} serviced — health restored", "Service complete")
        else:
            self._run(lambda: self.manager.send_to_maintenance(a.asset_id), f"{a.name} sent to maintenance",
                      "Sent to service")


class LoansPage(Page):
    TITLE = "Loans"
    EYEBROW = "CIRCULATION"
    SUBTITLE = "Everything currently borrowed and when it is due back"
    FILTERS = ["All", "Overdue", "Due soon", "On track"]

    def __init__(self, shell):
        u = shell.user
        if isinstance(u, Student):
            self.TITLE, self.SUBTITLE = "My loans", f"Items you have borrowed (limit {u.borrow_limit()})"
        elif isinstance(u, TeamHead):
            self.TITLE, self.SUBTITLE = "Team loans", f"Everything borrowed by the {u.team} team"
        super().__init__(shell)
        self.ret_btn = Button(self.tools, "Mark returned", self.return_selected, kind="success", icon="return", bg=BG)
        self.ret_btn.pack(side="left", padx=(0, 12))
        self.ret_btn.set_enabled(False)

        tiles = tk.Frame(self, bg=BG)
        tiles.pack(fill="x", padx=32)
        student = isinstance(u, Student)
        specs = [("active", "Active loans", "loans", INFO), ("overdue", "Overdue", "alert", BAD),
                 ("soon", "Due within 2 days", "clock", WARN),
                 ("people", "Slots used" if student else "Borrowers", "user", ACCENT)]
        self.tiles = {}
        for i, (key, label, icon, color) in enumerate(specs):
            tiles.columnconfigure(i, weight=1, uniform="t")
            box = RoundBox(tiles, pad=14, fit=True)
            box.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 14, 0))
            IconBadge(box.inner, icon, color, size=40).pack(side="left")
            t = tk.Frame(box.inner, bg=CARD)
            t.pack(side="left", padx=12)
            v = tk.Label(t, text="0", bg=CARD, fg=TEXT, font=font(18, "bold"))
            v.pack(anchor="w")
            tk.Label(t, text=label, bg=CARD, fg=MUTED, font=font(9)).pack(anchor="w")
            self.tiles[key] = v
            if key in ("overdue", "soon"):
                make_clickable(box, lambda k=key: self.filter.set("Overdue" if k == "overdue" else "Due soon")
                               or self.refresh())

        bar = tk.Frame(self, bg=BG)
        bar.pack(fill="x", padx=32, pady=14)
        self.filter = Segmented(bar, self.FILTERS, command=lambda v: self.refresh(), bg=BG)
        self.filter.pack(side="left")
        self.search = Field(bar, "Search item or borrower…", icon="search", width=300, height=38, clearable=True,
                            bg=BG, on_change=lambda: self.refresh())
        self.search.pack(side="left", padx=12)
        self.count_label = tk.Label(bar, text="", bg=BG, fg=SUBTLE, font=font(10))
        self.count_label.pack(side="right")

        box = RoundBox(self, pad=8)
        box.pack(fill="both", expand=True, padx=32, pady=(0, 26))
        cols = [Col("item", "Item", 260, stretch=1, draw=self._cell_item),
                Col("borrower", "Borrower", 250, draw=self._cell_borrower),
                Col("category", "Category", 130, draw=lambda c, x, y, w, a, bg, t: _cell_category(c, x, y, w, a, bg, t)),
                Col("due", "Due date", 160, draw=self._cell_due),
                Col("state", "Status", 150, draw=self._cell_state)]
        self.table = DataTable(box.inner, cols, row_h=58, iid=lambda a: a.asset_id, on_sort=None,
                               on_select=lambda a: self.ret_btn.set_enabled(a is not None),
                               on_open=lambda a: self.shell.open_assets(select_id=a.asset_id),
                               empty=("No loans here", "Nothing matches this filter"))
        for c in cols:
            c.sortable = False
        self.table.pack(fill="both", expand=True)

    @staticmethod
    def _cell_item(c, x, y, w, a, bg, tag):
        col = CAT_COLORS[a.category()]
        c.create_image(x + 17, y, image=round_image(34, 34, 10, mix(bg, col, .16), bg, border=mix(bg, col, .28)),
                       tags=tag)
        c.create_text(x + 17, y, text=a.category()[0], fill=mix(col, "#FFFFFF", .15), font=font(11, "bold"), tags=tag)
        fnt = font(10, "semi")
        c.create_text(x + 46, y - 9, text=truncate(a.name, fnt, w - 50), anchor="w", fill=TEXT, font=fnt, tags=tag)
        c.create_text(x + 46, y + 10, text=f"{a.asset_id}  ·  {a.location}", anchor="w", fill=SUBTLE, font=font(9),
                      tags=tag)

    def _cell_borrower(self, c, x, y, w, a, bg, tag):
        draw_avatar(c, x + 16, y, 32, a.borrower, bg, tags=tag)
        person = self.manager.user_by_name(a.borrower)
        c.create_text(x + 42, y - 9, text=a.borrower, anchor="w", fill=TEXT, font=font(10, "semi"), tags=tag)
        c.create_text(x + 42, y + 10, text=person.role() if person else "", anchor="w", fill=SUBTLE, font=font(9),
                      tags=tag)

    @staticmethod
    def _cell_due(c, x, y, w, a, bg, tag):
        c.create_text(x, y - 9, text=a.due_date.strftime("%d %b %Y"), anchor="w", fill=TEXT, font=font(10), tags=tag)
        c.create_text(x, y + 10, text=a.due_date.strftime("%A"), anchor="w", fill=SUBTLE, font=font(9), tags=tag)

    @staticmethod
    def _cell_state(c, x, y, w, a, bg, tag):
        days = (a.due_date - date.today()).days
        plural = lambda n: f"{n} day{'s' if n != 1 else ''}"
        if days < 0:
            draw_pill(c, x, y, f"{plural(-days)} late", BAD, bg, tags=tag)
        elif days == 0:
            draw_pill(c, x, y, "Due today", WARN, bg, tags=tag)
        else:
            draw_pill(c, x, y, f"{plural(days)} left", WARN if days <= 2 else GOOD, bg, tags=tag)

    def _loans(self):
        allowed = set(self.manager.borrowers_for(self.user))
        return [a for a in self.manager.all() if a.status == "Borrowed" and a.borrower in allowed]

    def refresh(self):
        if not hasattr(self, "table"):
            return
        loans = self._loans()
        today = date.today()
        self.tiles["active"].config(text=str(len(loans)))
        self.tiles["overdue"].config(text=str(sum(a.due_date < today for a in loans)))
        self.tiles["soon"].config(text=str(sum(0 <= (a.due_date - today).days <= 2 for a in loans)))
        if isinstance(self.user, Student):
            self.tiles["people"].config(text=f"{len(loans)} / {self.user.borrow_limit()}")
        else:
            self.tiles["people"].config(text=str(len({a.borrower for a in loans})))

        f, q = self.filter.get(), self.search.get().lower().strip()
        rows = []
        for a in loans:
            days = (a.due_date - today).days
            if f == "Overdue" and days >= 0 or f == "Due soon" and not 0 <= days <= 2 or f == "On track" and days <= 2:
                continue
            if q and q not in f"{a.name} {a.asset_id} {a.borrower}".lower():
                continue
            rows.append(a)
        rows.sort(key=lambda a: a.due_date)
        self.table.set_rows(rows)
        self.count_label.config(text=f"{len(rows)} of {len(loans)} loans")
        self.ret_btn.set_enabled(self.table.selected() is not None)

    def return_selected(self):
        a = self.table.selected()
        if not a:
            return
        try:
            self.manager.return_asset(a.asset_id)
        except ValueError as err:
            alert(self, "Not allowed", str(err))
            return
        self.table.sel = None
        self.shell.refresh_all()
        toast(self.app, f"{a.name} returned by {a.borrower}", "success", "Item returned")

    def show_person(self, name):
        self.filter.set("All", animate_=False)
        self.search.set(name)

    def on_shortcut(self, name):
        if name == "find":
            self.search.focus()


class CategoryPicker(tk.Frame):

    def __init__(self, parent, value, command=None, locked=False):
        super().__init__(parent, bg=PANEL)
        self.value, self.command, self.locked, self.tiles = value, command, locked, {}
        for i, cat in enumerate(ASSET_TYPES):
            self.columnconfigure(i % 3, weight=1, uniform="cat")
            box = RoundBox(self, fill=CARD, border=BORDER, radius=12, pad=10, fit=True)
            box.grid(row=i // 3, column=i % 3, sticky="ew", padx=(0 if i % 3 == 0 else 8, 0), pady=(0, 8))
            IconBadge(box.inner, text=cat[0], color=CAT_COLORS[cat], size=30).pack(side="left")
            lbl = tk.Label(box.inner, text=cat, bg=CARD, fg=TEXT, font=font(10, "semi"))
            lbl.pack(side="left", padx=10)
            self.tiles[cat] = (box, lbl)
            if not locked:
                make_clickable(box, lambda c=cat: self.set(c), hover=CARD_ALT)
        self._paint()

    def _paint(self):
        for cat, (box, lbl) in self.tiles.items():
            on = cat == self.value
            col = CAT_COLORS[cat]
            box.set_style(border=mix(PANEL, col, .7) if on else BORDER)
            lbl.config(fg=TEXT if on else (SUBTLE if self.locked else MUTED))

    def set(self, cat):
        if cat != self.value:
            self.value = cat
            self._paint()
            if self.command:
                self.command(cat)


class AssetDialog(Modal):
    def __init__(self, page, asset=None):
        self.page, self.manager, self.asset = page, page.manager, asset
        self.type_name = asset.category() if asset else "Tool"
        super().__init__(page, "Edit asset" if asset else "New asset",
                         f"{asset.asset_id} · update details and condition data" if asset
                         else "Pick a category, then fill in the details", icon="edit" if asset else "plus",
                         color=CAT_COLORS[self.type_name], width=640)
        c = self.content
        self._label(c, "CATEGORY" + ("  ·  fixed after creation" if asset else ""))
        CategoryPicker(c, self.type_name, self._type_changed, locked=bool(asset)).pack(fill="x", pady=(6, 6))

        self._label(c, "NAME")
        self.name = Field(c, "e.g. UR3e Cobot", var=tk.StringVar(value=asset.name if asset else ""), bg=PANEL)
        self.name.pack(fill="x", pady=(6, 12))
        two = tk.Frame(c, bg=PANEL)
        two.pack(fill="x")
        two.columnconfigure((0, 1), weight=1, uniform="two")
        l, r = tk.Frame(two, bg=PANEL), tk.Frame(two, bg=PANEL)
        l.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        r.grid(row=0, column=1, sticky="ew", padx=(8, 0))
        self._label(l, "LOCATION")
        self.loc = Field(l, "e.g. Shelf B2", var=tk.StringVar(value=asset.location if asset else ""), bg=PANEL)
        self.loc.pack(fill="x", pady=(6, 12))
        self._label(r, "VALUE (EGP)")
        self.cost = Field(r, "0", var=tk.StringVar(value=f"{asset.cost:.0f}" if asset else ""), bg=PANEL)
        self.cost.pack(fill="x", pady=(6, 12))

        self.extra_box = RoundBox(c, fill=CARD, border=BORDER, radius=14, pad=16, fit=True)
        self.extra_box.pack(fill="x", pady=(4, 0))
        self.extra_widgets = {}
        self.build_extras()
        self.add_buttons("Save changes" if asset else "Create asset", self.save, icon="check")

    @staticmethod
    def _label(parent, text):
        tk.Label(parent, text=text, bg=PANEL, fg=SUBTLE, font=font(8, "bold")).pack(anchor="w")

    def on_shown(self):
        self.name.focus()

    def _type_changed(self, cat):
        self.type_name = cat
        self.build_extras()

    def build_extras(self):
        f = self.extra_box.inner
        for w in f.winfo_children():
            w.destroy()
        cls = ASSET_TYPES[self.type_name]
        source = self.asset or cls("-", "", "", 0)
        col = CAT_COLORS[cls.__name__]
        head = tk.Frame(f, bg=CARD)
        head.pack(fill="x", pady=(0, 10))
        left = tk.Frame(head, bg=CARD)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=f"{cls.__name__.upper()} DETAILS", bg=CARD, fg=col, font=font(9, "bold")).pack(anchor="w")
        tk.Label(left, text="Health is calculated live from these values", bg=CARD, fg=SUBTLE,
                 font=font(9)).pack(anchor="w")
        self.prev_reason = tk.Label(left, text="", bg=CARD, fg=MUTED, font=font(9), wraplength=360, justify="left")
        self.prev_reason.pack(anchor="w", pady=(4, 0))
        self.prev_gauge = Gauge(head, size=70, thick=7, value_font=font(12, "bold"))
        self.prev_gauge.pack(side="right")

        grid = tk.Frame(f, bg=CARD)
        grid.pack(fill="x")
        grid.columnconfigure(1, weight=1)
        self.extra_widgets = {}
        for i, (attr, label, kind, _d) in enumerate(cls.FIELDS):
            tk.Label(grid, text=label, bg=CARD, fg=TEXT, font=font(10)).grid(row=i, column=0, sticky="w", pady=4)
            value = getattr(source, attr)
            if isinstance(kind, list):
                seg = Segmented(grid, kind, value=value, bg=CARD, fill=INPUT, height=36, size=9,
                                command=lambda v: self._preview())
                seg.grid(row=i, column=1, sticky="e", pady=4)
                self.extra_widgets[attr] = (kind, seg.get, seg)
            else:
                var = tk.StringVar(value=f"{value:.0f}" if isinstance(value, float) else str(value))
                fld = Field(grid, "0", var=var, width=150, height=36, bg=CARD, size=10,
                            on_change=lambda: self._preview())
                fld.grid(row=i, column=1, sticky="e", pady=4)
                self.extra_widgets[attr] = (kind, fld.get, fld)
        self._preview(animate_=False)

    def _read_extras(self, mark=False):
        extras, ok = {}, True
        for attr, (kind, getter, w) in self.extra_widgets.items():
            raw = getter()
            if isinstance(kind, list):
                extras[attr] = raw
                continue
            try:
                extras[attr] = kind(float(raw))
                if extras[attr] < 0:
                    raise ValueError
                if mark:
                    w.error(False)
            except ValueError:
                ok = False
                if mark:
                    w.error(True)
        return extras, ok

    def _preview(self, animate_=True):
        if not hasattr(self, "prev_gauge") or not self.prev_gauge.winfo_exists():
            return
        extras, ok = self._read_extras()
        if not ok:
            self.prev_reason.config(text="Enter valid numbers to preview health")
            return
        tmp = ASSET_TYPES[self.type_name]("-", "", "", 0)
        tmp.set_extras(extras)
        h = tmp.health()
        self.prev_gauge.set(h, animate_=animate_)
        self.prev_reason.config(text=f"{tmp.health_label()} · {tmp.health_reason()}", fg=health_color(h))

    def save(self):
        name, loc, cost = self.name.get().strip(), self.loc.get().strip(), self.cost.get().strip()
        problems = []
        self.name.error(not name)
        self.loc.error(not loc)
        if not name or not loc:
            problems.append("Name and location are required.")
        try:
            cost = float(cost or 0)
            if cost < 0:
                raise ValueError
            self.cost.error(False)
        except ValueError:
            self.cost.error(True)
            problems.append("Value must be a positive number.")
        extras, ok = self._read_extras(mark=True)
        if not ok:
            problems.append("Detail fields must be positive numbers.")
        if problems:
            self.error("  ".join(problems))
            return
        if self.asset:
            self.manager.update_asset(self.asset.asset_id, name, loc, cost, extras)
            msg, title = f"{self.asset.asset_id} · {name} updated", "Changes saved"
        else:
            a = self.manager.create_asset(self.type_name, name, loc, cost, extras)
            self.page.selected_id = a.asset_id
            msg, title = f"{a.asset_id} · {a.name} added to the inventory", "Asset created"
        self.close()
        self.page.shell.refresh_all()
        if not self.asset:
            self.page.table.select_id(self.page.selected_id)
        toast(self.page.app, msg, "success", title)


class BorrowDialog(Modal):
    PERIODS = {"1 day": 1, "3 days": 3, "1 week": 7, "2 weeks": 14, "30 days": 30}

    def __init__(self, page, asset):
        self.page, self.manager, self.asset, self.user = page, page.manager, asset, page.user
        super().__init__(page, "Borrow item", "Register a loan — the due date follows the loan period",
                         icon="loans", color=INFO, width=500)
        c = self.content
        card = RoundBox(c, fill=CARD, border=BORDER, radius=14, pad=14, fit=True)
        card.pack(fill="x", pady=(0, 16))
        col = CAT_COLORS[asset.category()]
        IconBadge(card.inner, text=asset.category()[0], color=col, size=42).pack(side="left")
        t = tk.Frame(card.inner, bg=CARD)
        t.pack(side="left", padx=12, fill="x", expand=True)
        tk.Label(t, text=asset.name, bg=CARD, fg=TEXT, font=font(12, "bold")).pack(anchor="w")
        tk.Label(t, text=f"{asset.asset_id}  ·  {asset.location}", bg=CARD, fg=SUBTLE, font=mono(9)).pack(anchor="w")
        h = asset.health()
        tk.Label(card.inner, text=f"{h:.0f}%", bg=CARD, fg=health_color(h), font=font(14, "bold")).pack(side="right")

        AssetDialog._label(c, "BORROWER")
        choices = self.manager.borrowers_for(self.user)
        self.borrower = tk.StringVar(value=self.user.full_name if self.user.full_name in choices else choices[0])
        Select(c, choices, self.borrower, command=lambda v: self._update(), bg=PANEL,
               disabled=len(choices) <= 1).pack(fill="x", pady=(6, 4))
        self.limit_lbl = tk.Label(c, bg=PANEL, fg=SUBTLE, font=font(9), anchor="w")
        self.limit_lbl.pack(fill="x", pady=(0, 14))

        AssetDialog._label(c, "LOAN PERIOD")
        self.period = Segmented(c, list(self.PERIODS), value="1 week", bg=PANEL, command=lambda v: self._update())
        self.period.pack(anchor="w", pady=(6, 12))
        due = RoundBox(c, fill=mix(PANEL, INFO, .08), border=mix(PANEL, INFO, .3), radius=12, pad=12, fit=True)
        due.pack(fill="x")
        ic = tk.Canvas(due.inner, width=22, height=22, bg=due.fill, highlightthickness=0)
        ic.pack(side="left")
        draw_icon(ic, "calendar", 11, 11, 15, INFO, 1.8)
        self.due_lbl = tk.Label(due.inner, bg=due.fill, fg=TEXT, font=font(10, "semi"))
        self.due_lbl.pack(side="left", padx=10)
        self._update()
        self.add_buttons("Confirm borrow", self.confirm, icon="check")

    def _days(self):
        return self.PERIODS[self.period.get()]

    def _update(self):
        due = date.today() + timedelta(days=self._days())
        self.due_lbl.config(text=f"Due back {due:%A, %d %B %Y}")
        person = self.manager.user_by_name(self.borrower.get())
        limit = person.borrow_limit() if person else None
        n = len(self.manager.borrowed_by(self.borrower.get()))
        if limit is None:
            self.limit_lbl.config(text=f"Currently holding {n} item(s)  ·  no borrowing limit", fg=SUBTLE)
        else:
            full = n >= limit
            self.limit_lbl.config(text=f"Holding {n} of {limit} allowed items" + ("  ·  limit reached" if full else ""),
                                  fg=BAD if full else SUBTLE)

    def confirm(self):
        try:
            self.manager.borrow(self.asset.asset_id, self.borrower.get(), self._days(), self.user)
        except ValueError as err:
            self.error(str(err))
            return
        self.close()
        self.page.shell.refresh_all()
        toast(self.page.app, f"{self.asset.name} → {self.borrower.get()}, due in {self.period.get()}", "success",
              "Loan registered")


class CommandPalette(RoundBox):
    ROW_H, HEAD_H, MAX_ASSETS = 50, 30, 6

    def __init__(self, shell):
        super().__init__(shell.app, fill=PANEL, border=BORDER_HI, radius=18, pad=10, fit=True, width=660, bg=BG)
        self.shell, self.sel, self.rows = shell, 0, []
        self.field = Field(self.inner, "Search assets, people, pages and actions…", icon="search", height=50,
                           bg=PANEL, size=12, on_change=lambda: self._rebuild())
        self.field.pack(fill="x")
        self.list = tk.Canvas(self.inner, bg=PANEL, height=10, highlightthickness=0, bd=0)
        self.list.pack(fill="x", pady=(8, 2))
        foot = tk.Frame(self.inner, bg=PANEL)
        foot.pack(fill="x", pady=(4, 2))
        for key, label in (("↑↓", "navigate"), ("↵", "open"), ("esc", "close")):
            Pill(foot, key, MUTED, bg=PANEL, dot=False, size=8).pack(side="left", padx=(6, 4))
            tk.Label(foot, text=label, bg=PANEL, fg=SUBTLE, font=font(9)).pack(side="left", padx=(0, 8))
        tk.Label(foot, text="LabManager quick search", bg=PANEL, fg=mix(SUBTLE, PANEL, .3),
                 font=font(8)).pack(side="right", padx=6)
        e = self.field.entry
        e.bind("<Down>", lambda ev: self._move(1))
        e.bind("<Up>", lambda ev: self._move(-1))
        e.bind("<Return>", lambda ev: self._run())
        e.bind("<Escape>", lambda ev: self.close())
        self.list.bind("<Motion>", self._motion)
        self.list.bind("<Button-1>", lambda ev: (self._motion(ev), self._run()))
        self.place(relx=.5, y=70, anchor="n")
        self.raise_widget()
        self._click_id = shell.app.bind("<Button-1>", self._outside, add="+")
        self._rebuild()
        self.after(10, self.field.focus)
        animate(self, 200, lambda t: self.place_configure(y=50 + 20 * t), key="drop")

    def _entries(self):
        q = self.field.get().strip().lower()
        sh, m, u = self.shell, self.shell.app.manager, self.shell.user
        icons = {"Dashboard": "dashboard", "Assets": "box", "Loans": "loans"}
        pages = [dict(title=sh.pages[k].TITLE if k != "Dashboard" else "Dashboard", sub=f"Go to page  ·  Ctrl+{i + 1}",
                      icon=icons[k], color=ACCENT, action=lambda k=k: sh.show(k)) for i, k in enumerate(sh.pages)]
        actions = []
        if u.can_manage():
            actions.append(dict(title="New asset", sub="Add equipment to the inventory  ·  Ctrl+N", icon="plus",
                                color=GOOD, action=lambda: (sh.show("Assets"), sh.pages["Assets"].add())))
        actions += [
            dict(title="Show overdue items", sub="Everything past its return date", icon="alert", color=BAD,
                 action=lambda: sh.open_assets(status="Overdue")),
            dict(title="Items needing attention", sub="Sorted by health, worst first", icon="wrench", color=WARN,
                 action=lambda: sh.open_assets(sort="health")),
            dict(title="Sign out", sub=f"Signed in as {u.full_name}", icon="logout", color=MUTED,
                 action=sh.app.show_login)]
        out = []
        match = lambda d: not q or q in d["title"].lower()
        if any(map(match, pages)):
            out += [("Pages", None)] + [("item", d) for d in pages if match(d)]
        if any(map(match, actions)):
            out += [("Actions", None)] + [("item", d) for d in actions if match(d)]
        if q:
            assets = m.search(q)[:self.MAX_ASSETS]
            if assets:
                out.append(("Assets", None))
                for a in assets:
                    out.append(("item", dict(title=a.name, sub=f"{a.asset_id}  ·  {a.category()}  ·  {a.location}",
                                             letter=a.category()[0], color=CAT_COLORS[a.category()],
                                             status=a.display_status,
                                             action=lambda a=a: sh.open_assets(select_id=a.asset_id))))
            people = [n for n in m.borrowers_for(u) if q in n.lower()][:4]
            if people:
                out.append(("People", None))
                for n in people:
                    p = m.user_by_name(n)
                    held = len(m.borrowed_by(n))
                    out.append(("item", dict(title=n, sub=f"{p.role()}  ·  {held} item(s) on loan", person=n,
                                             action=lambda n=n: (sh.show("Loans"), sh.pages["Loans"].show_person(n)))))
        return out

    def _rebuild(self):
        self.rows = self._entries()
        self.items = [i for i, (k, _) in enumerate(self.rows) if k == "item"]
        self.sel = 0
        self._render()

    def _render(self):
        c = self.list
        c.delete("all")
        W = 640
        y = 0
        self.spans = []
        if not self.items:
            c.config(height=90)
            c.create_text(W / 2, 36, text="No results", fill=TEXT, font=font(11, "semi"))
            c.create_text(W / 2, 60, text="Try an asset name, ID, location or a person", fill=SUBTLE, font=font(9))
            return
        sel_row = self.items[self.sel] if self.items else None
        for i, (kind, d) in enumerate(self.rows):
            if kind != "item":
                c.create_text(14, y + self.HEAD_H / 2 + 3, text=kind.upper(), anchor="w", fill=SUBTLE,
                              font=font(8, "bold"))
                y += self.HEAD_H
                continue
            on = i == sel_row
            bg = CARD_HI if on else PANEL
            if on:
                draw_round(c, 2, y + 2, W - 2, y + self.ROW_H - 2, 12, bg, PANEL, mix(ACCENT, bg, .45))
            ym = y + self.ROW_H // 2
            if "person" in d:
                draw_avatar(c, 30, ym, 34, d["person"], bg)
            else:
                col = d["color"]
                c.create_image(30, ym, image=round_image(34, 34, 10, mix(bg, col, .16), bg, border=mix(bg, col, .3)))
                if "letter" in d:
                    c.create_text(30, ym, text=d["letter"], fill=mix(col, "#FFFFFF", .15), font=font(11, "bold"))
                else:
                    draw_icon(c, d["icon"], 30, ym, 15, mix(col, "#FFFFFF", .15), 1.8)
            c.create_text(58, ym - 9, text=d["title"], anchor="w", fill=TEXT, font=font(10, "semi"))
            c.create_text(58, ym + 10, text=d["sub"], anchor="w", fill=SUBTLE, font=font(9))
            if "status" in d:
                draw_pill(c, W - 48, ym, d["status"], STATUS_COLORS[d["status"]], bg, anchor="e")
            if on:
                draw_icon(c, "return", W - 24, ym, 13, MUTED, 1.8)
            self.spans.append((y, y + self.ROW_H, i))
            y += self.ROW_H
        c.config(height=y)

    def _move(self, d):
        if self.items:
            self.sel = (self.sel + d) % len(self.items)
            self._render()
        return "break"

    def _motion(self, e):
        for a, b, i in self.spans:
            if a <= e.y < b and i in self.items:
                idx = self.items.index(i)
                if idx != self.sel:
                    self.sel = idx
                    self._render()
                self.list.config(cursor="hand2")
                return

    def _run(self):
        if not self.items:
            return
        action = self.rows[self.items[self.sel]][1]["action"]
        self.close()
        action()

    def _outside(self, e):
        try:
            w = e.widget
            while w is not None:
                if w is self:
                    return
                w = w.master
        except AttributeError:
            pass
        self.close()

    def close(self):
        if not self.winfo_exists():
            return
        try:
            self.shell.app.unbind("<Button-1>", self._click_id)
        except tk.TclError:
            pass
        self.shell.palette = None
        self.destroy()


class NavBar(tk.Canvas):
    ITEM_H = 46

    def __init__(self, parent, items, command, width=216):
        super().__init__(parent, width=width, height=len(items) * self.ITEM_H, bg=SIDEBAR, highlightthickness=0,
                         bd=0, cursor="hand2")
        self.items, self.command, self.W = items, command, width
        self.active, self.hover, self.pill_y, self.badges = None, None, 0.0, {}
        self.bind("<Motion>", lambda e: self._set_hover(self._at(e.y)))
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<Button-1>", lambda e: self._at(e.y) is not None and self.command(self.items[self._at(e.y)][0]))

    def _at(self, y):
        i = int(y // self.ITEM_H)
        return i if 0 <= i < len(self.items) else None

    def _set_hover(self, i):
        if i != self.hover:
            self.hover = i
            self._render()

    def _render(self):
        self.delete("all")
        IH, W = self.ITEM_H, self.W
        active_i = next((i for i, it in enumerate(self.items) if it[0] == self.active), None)
        if self.hover is not None and self.hover != active_i:
            y = self.hover * IH
            draw_round(self, 0, y + 3, W, y + IH - 3, 11, mix(SIDEBAR, CARD_ALT, .7), SIDEBAR)
        if active_i is not None:
            py = self.pill_y
            fill = mix(SIDEBAR, ACCENT, .17)
            draw_round(self, 0, py + 3, W, py + IH - 3, 11, fill, SIDEBAR, mix(SIDEBAR, ACCENT, .4))
            draw_round(self, 0, py + 14, 3, py + IH - 14, 1, ACCENT, fill)
        for i, (key, label, icon) in enumerate(self.items):
            y = i * IH + IH / 2
            on = key == self.active
            col = TEXT if on or i == self.hover else MUTED
            draw_icon(self, icon, 26, y, 16, "#A99FFF" if on else col, 1.8)
            self.create_text(50, y, text=label, anchor="w", fill=col, font=font(11, "semi"))
            n, color = self.badges.get(key, (0, None))
            if n:
                bg = fill if on and abs(self.pill_y - i * IH) < 2 else SIDEBAR
                t = str(n)
                bw = max(24, measure(t, font(8, "bold")) + 14)
                draw_round(self, W - 12 - bw, y - 10, W - 12, y + 10, 10, mix(bg, color, .22), bg, mix(bg, color, .45))
                self.create_text(W - 12 - bw / 2, y, text=t, fill=mix(color, "#FFFFFF", .35), font=font(8, "bold"))

    def select(self, key, animate_=True):
        old = self.pill_y
        self.active = key
        i = next(i for i, it in enumerate(self.items) if it[0] == key)
        new = i * self.ITEM_H

        def step(t):
            self.pill_y = old + (new - old) * t
            self._render()
        if animate_ and old != new:
            animate(self, 280, step, key="pill", ease=ease_in_out)
        else:
            step(1)

    def set_badge(self, key, n, color):
        self.badges[key] = (n, color)
        self._render()


class Shell(tk.Frame):
    def __init__(self, app, user):
        super().__init__(app, bg=BG)
        self.app, self.user, self.palette, self.bells = app, user, None, []

        side = tk.Frame(self, bg=SIDEBAR, width=248)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        tk.Frame(self, bg=BORDER, width=1).pack(side="left", fill="y")

        brand = tk.Canvas(side, width=248, height=50, bg=SIDEBAR, highlightthickness=0)
        brand.pack(pady=(24, 22))
        brand.create_image(24, 5, image=round_image(40, 40, 12, ACCENT, SIDEBAR, fill2=CYAN), anchor="nw")
        draw_icon(brand, "spark", 44, 25, 20, "#FFFFFF", 2.2)
        brand.create_text(76, 16, text="LabManager", anchor="w", fill=TEXT, font=font(14, "bold"))
        brand.create_text(76, 36, text="Robotics Lab", anchor="w", fill=SUBTLE, font=font(9))

        tk.Label(side, text="MENU", bg=SIDEBAR, fg=SUBTLE, font=font(8, "bold")).pack(anchor="w", padx=30, pady=(0, 6))

        self.content = tk.Frame(self, bg=BG)
        self.content.pack(side="left", fill="both", expand=True)

        self.pages = {}
        for key, cls in (("Dashboard", DashboardPage), ("Assets", AssetsPage), ("Loans", LoansPage)):
            if key == "Dashboard" and not user.can_manage():
                continue
            self.pages[key] = cls(self)
        icons = {"Dashboard": "dashboard", "Assets": "box", "Loans": "loans"}
        self.nav = NavBar(side, [(k, p.TITLE if k == "Loans" else k, icons[k]) for k, p in self.pages.items()],
                          self.show)
        self.nav.pack(padx=16)

        prof = RoundBox(side, fill=CARD, border=BORDER, radius=14, pad=12, fit=True)
        prof.pack(side="bottom", fill="x", padx=16, pady=(10, 20))
        Avatar(prof.inner, user.full_name, size=38).pack(side="left")
        Button(prof.inner, icon="logout", kind="subtle", command=app.show_login).pack(side="right")
        txt = tk.Frame(prof.inner, bg=CARD)
        txt.pack(side="left", padx=10, fill="x", expand=True)
        tk.Label(txt, text=truncate(user.full_name.strip(), font(10, "semi"), 100), bg=CARD, fg=TEXT,
                 font=font(10, "semi"), anchor="w").pack(fill="x")
        tk.Label(txt, text=truncate(user.role(), font(9), 100), bg=CARD, fg=SUBTLE, font=font(9),
                 anchor="w").pack(fill="x")

        hc = RoundBox(side, fill=CARD, border=BORDER, radius=14, pad=12, fit=True)
        hc.pack(side="bottom", fill="x", padx=16)
        self.side_gauge = Gauge(hc.inner, size=58, thick=6, value_font=font(11, "bold"))
        self.side_gauge.pack(side="left")
        t = tk.Frame(hc.inner, bg=CARD)
        t.pack(side="left", padx=10)
        tk.Label(t, text="Inventory health", bg=CARD, fg=TEXT, font=font(10, "semi")).pack(anchor="w")
        self.side_lbl = tk.Label(t, text="", bg=CARD, fg=SUBTLE, font=font(9), justify="left")
        self.side_lbl.pack(anchor="w")
        self.clock_lbl = tk.Label(side, text="", bg=SIDEBAR, fg=SUBTLE, font=font(9))
        self.clock_lbl.pack(side="bottom", pady=(0, 10))
        self._tick_clock()

        self.current = None
        self.update_side()
        self.show(next(iter(self.pages)), animate_=False)

    def _tick_clock(self):
        if self.winfo_exists():
            self.clock_lbl.config(text=datetime.now().strftime("%A %d %b  ·  %H:%M:%S"))
            self.after(1000, self._tick_clock)

    def build_global_tools(self, parent):
        trig = RoundBox(parent, fill=CARD, border=BORDER, radius=10, pad=5, width=250, height=38)
        trig.pack(side="left")
        f = trig.inner
        ic = tk.Canvas(f, width=26, height=28, bg=CARD, highlightthickness=0)
        ic.pack(side="left", padx=(4, 0))
        draw_icon(ic, "search", 13, 14, 14, SUBTLE, 1.8)
        ic.set_bg = lambda c, ic=ic: (ic.config(bg=c), ic.delete("all"), draw_icon(ic, "search", 13, 14, 14, SUBTLE, 1.8))
        tk.Label(f, text="Quick search…", bg=CARD, fg=SUBTLE, font=font(10)).pack(side="left", padx=4)
        Pill(f, "Ctrl K", MUTED, bg=CARD, dot=False, size=8).pack(side="right", padx=4)
        make_clickable(trig, self.open_palette)
        bell = Button(parent, icon="bell", kind="ghost", bg=BG, command=lambda: self.open_assets(status="Overdue"))
        bell.pack(side="left", padx=(10, 0))
        self.bells.append(bell)

    def show(self, key, animate_=True):
        if key not in self.pages:
            return
        if self.current:
            self.pages[self.current].pack_forget()
        self.nav.select(key, animate_)
        self.current = key
        page = self.pages[key]
        page.pack(fill="both", expand=True)
        page.refresh()
        page.on_show()

    def open_assets(self, category="All", status="All", sort=None, select_id=None):
        self.show("Assets")
        self.pages["Assets"].apply_filter(category, status, sort, select_id)

    def update_side(self):
        m = self.app.manager
        s = m.stats()
        self.side_gauge.set(s["avg_health"], animate_=False)
        self.side_lbl.config(text=f"{s['available']} of {s['total']} available\n{s['maintenance']} in service")
        allowed = set(m.borrowers_for(self.user))
        loans = [a for a in m.all() if a.status == "Borrowed" and a.borrower in allowed]
        late = sum(a.is_overdue for a in loans)
        if "Loans" in self.pages:
            self.nav.set_badge("Loans", len(loans), BAD if late else INFO)
        self.nav.set_badge("Assets", s["attention"], WARN) if self.user.can_manage() else None
        for b in self.bells:
            b.set_badge(late)

    def refresh_all(self):
        for page in self.pages.values():
            page.refresh()
        self.update_side()

    def open_palette(self):
        if self.palette is None or not self.palette.winfo_exists():
            self.palette = CommandPalette(self)

    def on_shortcut(self, name):
        if self.palette and name != "palette":
            return
        keys = list(self.pages)
        if name == "palette":
            if self.palette:
                self.palette.close()
            else:
                self.open_palette()
        elif name.startswith("page") and int(name[4:]) <= len(keys):
            self.show(keys[int(name[4:]) - 1])
        elif name == "new" and self.user.can_manage():
            self.show("Assets")
            self.pages["Assets"].add()
        elif name == "refresh":
            self.refresh_all()
            toast(self.app, "All pages reloaded from the database", "info", "Refreshed")
        elif name == "find" and hasattr(self.pages[self.current], "on_shortcut"):
            self.pages[self.current].on_shortcut("find")


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        F.init(self)
        self.title("Robotics Lab Manager")
        self.configure(bg=BG)
        self.minsize(1280, 760)
        w, h = 1440, 880
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 3)
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.option_add("*Font", font(10))
        self._set_icon()
        self.manager = LabManager()
        self.toaster = Toaster(self)
        self.screen = None
        for seq, name in (("<Control-k>", "palette"), ("<Control-K>", "palette"), ("<Control-n>", "new"),
                          ("<Control-N>", "new"), ("<F5>", "refresh"), ("<Control-f>", "find"),
                          ("<Control-F>", "find"), ("<Control-Key-1>", "page1"), ("<Control-Key-2>", "page2"),
                          ("<Control-Key-3>", "page3")):
            self.bind(seq, lambda e, n=name: self.shortcut(n))
        self.bind_all("<MouseWheel>", self._wheel)
        self.bind_all("<Button-4>", self._wheel)
        self.bind_all("<Button-5>", self._wheel)
        self.show_login()
        dark_titlebar(self)
        fade_in(self, 320)

    def _set_icon(self):
        base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        path = os.path.join(base, "app.ico")
        if os.path.exists(path):
            try:
                self.iconbitmap(path)
            except tk.TclError:
                pass

    def _wheel(self, e):
        try:
            w = self.winfo_containing(e.x_root, e.y_root)
        except (KeyError, tk.TclError):
            return
        while w is not None and not hasattr(w, "wheel_scroll"):
            w = getattr(w, "master", None)
        if w is not None:
            w.wheel_scroll(-1 if getattr(e, "num", None) == 4 or getattr(e, "delta", 0) > 0 else 1)

    def shortcut(self, name):
        if hasattr(self.screen, "on_shortcut"):
            self.screen.on_shortcut(name)
            return "break"

    @staticmethod
    def clock():
        return datetime.now().strftime("%H:%M:%S")

    def _swap(self, screen):
        for t in list(self.toaster.items):
            t.destroy()
        self.toaster.items.clear()
        if self.screen:
            self.screen.destroy()
        self.screen = screen
        screen.pack(fill="both", expand=True)

    def show_login(self):
        self._swap(LoginScreen(self))

    def show_main(self, user):
        self._swap(Shell(self, user))
        toast(self, f"Signed in as {user.role()}", "success", f"Welcome, {user.full_name.split()[0]}")


if __name__ == "__main__":
    App().mainloop()