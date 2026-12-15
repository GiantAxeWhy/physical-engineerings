"""Data Hall 1 (hall_seed000_d000) coordinated IFC4 model & MEP routing script.

Self-contained deterministic generator using ifcopenshell==0.8.4 and numpy only.
All coordinates, dimensions, schedules, and code clearances are reconciled from
drawings A-101, A-301, A-601, A-602, M-101, E-101, and F-101 (Rev 2, 2026-07-27).

Usage:
    python3 output/solution.py [output_ifc_path]
"""

from __future__ import annotations

import hashlib
import math
import os
import sys
from typing import Dict, List, Optional, Tuple

import ifcopenshell
import ifcopenshell.api.aggregate
import ifcopenshell.api.context
import ifcopenshell.api.geometry
import ifcopenshell.api.project
import ifcopenshell.api.pset
import ifcopenshell.api.root
import ifcopenshell.api.spatial
import ifcopenshell.api.system
import ifcopenshell.api.unit
import ifcopenshell.guid
import numpy as np


# ---------------------------------------------------------------------------
# Reconciled Hall Constants (all lengths in millimetres unless noted)
# ---------------------------------------------------------------------------
HALL_LENGTH_X = 27000.0
HALL_WIDTH_Y = 21000.0
TILE_SIZE = 600.0

ELEV_STRUCTURAL_SLAB = -900.0
ACCESS_FLOOR_THK = 35.0
ELEV_FINISHED_FLOOR = 0.0
ELEV_CEILING_SOFFIT = 3600.0
ELEV_MIN_CLEAR_HEIGHT = 2600.0
SPRINKLER_DROP = 25.4
ELEV_CEILING_DEFLECTOR = ELEV_CEILING_SOFFIT - SPRINKLER_DROP  # 3574.6 mm
SPRINKLER_STANDOFF = 460.0
UNDERFLOOR_CLEAR_BELOW_PANEL = 20.0
UNDERFLOOR_ZONE_TOP = -ACCESS_FLOOR_THK - UNDERFLOOR_CLEAR_BELOW_PANEL  # -55.0 mm

# Structural columns: 600 x 600 mm, FF (0) to soffit (+3600)
COL_WIDTH = 600.0
COL_DEPTH = 600.0
COL_HEIGHT = 3600.0
COLUMNS: List[Tuple[str, float, float]] = [
    ("COL-A1", 8400.0, 8400.0),
    ("COL-B1", 16800.0, 8400.0),
    ("COL-C1", 25200.0, 8400.0),
    ("COL-A2", 8400.0, 16800.0),
    ("COL-B2", 16800.0, 16800.0),
    ("COL-C2", 25200.0, 16800.0),
]

# Cabinet & In-row CRAH rows (A-101, A-601)
ROW_START_X = 1800.0
CROSS_AISLE_EAST_X = 11400.0
CROSS_AISLE_WEST_DOOR_X = 10200.0  # 1200 mm clear cross aisle [10200, 11400]

CAB_DEPTH = 1200.0
CAB_HEIGHT = 2000.0
CAB_WIDTH_C1 = 600.0
CAB_WIDTH_N1 = 800.0
CAB_RU = 42
CAB_KW = 8.0
CAB_LOAD_KG = 1363.0

INROW_CRAH_WIDTH = 600.0
INROW_CRAH_DEPTH = 1200.0
INROW_CRAH_HEIGHT = 2000.0
INROW_CRAH_KW = 50.0
INROW_CRAH_AIRFLOW = 9000.0

ROW_SPECS: List[Tuple[str, float, str, List[Tuple[str, int]]]] = [
    ("A", 3000.0, "SOUTH", [("C1", 4), ("CU", 1), ("C1", 3), ("N1", 1), ("C1", 3), ("CU", 1), ("CA", 1), ("C1", 6), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("B", 6000.0, "NORTH", [("C1", 4), ("CU", 1), ("C1", 5), ("N1", 2), ("CU", 1), ("CA", 1), ("C1", 7), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("C", 8400.0, "SOUTH", [("C1", 3), ("CU", 1), ("C1", 6), ("OMIT600", 2), ("CU", 1), ("CA", 1), ("N1", 1), ("C1", 4), ("CU", 1), ("SP", 1), ("C1", 1), ("OMIT600", 2), ("C1", 3)]),
    ("D", 11400.0, "NORTH", [("C1", 4), ("CU", 1), ("C1", 3), ("N1", 2), ("C1", 2), ("CU", 1), ("CA", 1), ("C1", 7), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("E", 13800.0, "SOUTH", [("C1", 4), ("CU", 1), ("C1", 5), ("N1", 1), ("C1", 1), ("CU", 1), ("CA", 1), ("C1", 6), ("SP", 1), ("CU", 1), ("C1", 5)]),
    ("F", 16800.0, "NORTH", [("C1", 4), ("CU", 1), ("C1", 5), ("OMIT600", 2), ("CU", 1), ("CA", 1), ("N1", 2), ("C1", 5), ("SP", 1), ("OMIT600", 1), ("CU", 1), ("C1", 4)]),
]

# Perimeter CRAHs (A-101, A-601, M-101): 1200 x 900 x 2000, facing NORTH
PERIM_CRAH_W = 1200.0
PERIM_CRAH_D = 900.0
PERIM_CRAH_H = 2000.0
PERIM_CRAH_KW = 100.0
PERIM_CRAH_AIRFLOW = 20000.0
PERIM_CRAHS: List[Tuple[str, float, float, str]] = [
    ("CRAH-01", 600.0, 0.0, "B01"),
    ("CRAH-02", 9000.0, 0.0, "P01"),
    ("CRAH-03", 16800.0, 0.0, "AC01"),
    ("CRAH-04", 25200.0, 0.0, "AQ01"),
]

# PDUs (A-101 Note 8, A-601, E-101): 762 x 813 x 1959, front flush with served row front
PDU_W = 762.0
PDU_D = 813.0
PDU_H = 1959.0
PDU_KVA = 225.0
PDU_WORK_SPACE = 900.0
PDU_DEDICATED_SPACE = 1800.0
PDUS: List[Tuple[str, str, float, float, str, str]] = [
    # (tag, serves_row, x_sw, y_sw, facing, tile)
    ("PDU-01", "A", 21000.0, 2400.0, "SOUTH", "AJ05"),
    ("PDU-02", "B", 21600.0, 6600.0 - PDU_D, "NORTH", "AK10"),
    ("PDU-03", "C", 21200.0, 7800.0, "SOUTH", "AJ14"),
    ("PDU-04", "D", 21600.0, 12000.0 - PDU_D, "NORTH", "AK19"),
    ("PDU-05", "E", 21000.0, 13200.0, "SOUTH", "AJ23"),
    ("PDU-06", "F", 22000.0, 17400.0 - PDU_D, "NORTH", "AK28"),
]

# Cold-Aisle Containment (A-101, A-301, A-602)
CAC_ROOF_WIDTH = 1400.0
CAC_ROOF_THK = 55.5
CAC_ROOF_UNDERSIDE = 2000.0
CAC_DOOR_THK = 60.0
CAC_DOOR_HEIGHT = 2055.5
CAC_AISLES: List[Tuple[str, str, float]] = [
    ("CAC-BC", "B/C", 7200.0),
    ("CAC-DE", "D/E", 12600.0),
]
# West panel [1800, 10140] + doors [1740, 1800] & [10140, 10200] (keeps cross aisle [10200, 11400] clear)
# East panel [11400, 19800] + doors [11340, 11400] & [19800, 19860] (0.0 mm overlap with all cabinets & roofs)
CAC_ROOF_X_SPANS: List[Tuple[str, float, float]] = [
    ("W", 1800.0, 10140.0),
    ("E", 11400.0, 19800.0),
]
CAC_DOOR_X_SPANS: List[Tuple[int, float, float]] = [
    (1, 1740.0, 1800.0),
    (2, 10140.0, 10200.0),
    (3, 11340.0, 11400.0),
    (4, 19800.0, 19860.0),
]

# Sprinkler Heads (F-101, A-301): 63 ceiling + 16 in-aisle = 79 heads
SPK_RADIUS = 25.0
IN_AISLE_DEFLECTOR_Z = 1890.0
IN_AISLE_X_POSITIONS: List[float] = [
    2300.0,
    4766.6667,
    7233.3333,
    9700.0,
    11900.0,
    14366.6667,
    16833.3333,
    19300.0,
]

# Service Cross-Sections (A-602, E-101, M-101)
TRAY_W = 683.0
TRAY_H = 127.0
BUSWAY_W = 128.0
BUSWAY_H = 147.0
CHW_BARE_OD = 114.3
CHW_INSUL_THK = 25.4
CHW_JACKET_OD = 168.3  # ASTM C585 jacket OD per M-101 Note 4
CHW_RADIUS = CHW_JACKET_OD / 2.0  # 84.15 mm

# Service Entry Coordinates (M-101, E-101)
ENTRY_X = 0.0
ENTRY_Y = 9900.0

# Coordinated Service Elevations (strictly disjoint tiers; zero clash; > 2700 mm tray-busway separation)
# - Power Busway (BW-1): OVERHEAD Z = [2650.0, 2797.0] (>= 2600 headroom; 777.6 mm below 3574.6 deflector >= 460 mm)
# - Telecom Tray (CT-1): UNDER-FLOOR Z = [-200.0, -73.0] (38 mm below -35 panel >= 20 mm; 2723 mm below busway >= 300 mm)
# - Chilled Water (CHW-1): UNDER-FLOOR Z_center = -500.0, Z = [-584.15, -415.85] (even with +25.4 mm halo: [-609.55, -390.45])
BUSWAY_Z_BOT = 2650.0
TRAY_Z_BOT = -200.0
CHW_Z_CENTER = -500.0


# ---------------------------------------------------------------------------
# Helper Functions
# ---------------------------------------------------------------------------
def deterministic_guid(key: str) -> str:
    """Create a deterministic, IFC4-valid 22-character GlobalId from a string key."""
    digest = hashlib.md5(f"hall_seed000_d000::{key}".encode("utf-8")).hexdigest()
    return ifcopenshell.guid.compress(digest)


def col_letter(idx: int) -> str:
    """Convert 0-based tile column index to Excel-style letter (A..Z, AA..AS)."""
    if idx < 26:
        return chr(ord("A") + idx)
    return chr(ord("A") + idx // 26 - 1) + chr(ord("A") + idx % 26)


def tile_address(x_sw: float, y_sw: float) -> str:
    """Compute tile address from SW corner coordinates per A-101 Plan Note 3."""
    cx = int(math.floor((x_sw + 1e-6) / TILE_SIZE))
    cy = int(math.floor((y_sw + 1e-6) / TILE_SIZE)) + 1
    return f"{col_letter(cx)}{cy:02d}"


def make_placement_matrix(
    x_mm: float,
    y_mm: float,
    z_mm: float,
    rot_z_deg: float = 0.0,
) -> np.ndarray:
    """Build 4x4 placement matrix with translation in METRES (required by ifcopenshell.api)."""
    rad = math.radians(rot_z_deg)
    c, s = math.cos(rad), math.sin(rad)
    m = np.eye(4, dtype=float)
    m[0, 0] = c
    m[0, 1] = -s
    m[1, 0] = s
    m[1, 1] = c
    m[0, 3] = x_mm / 1000.0
    m[1, 3] = y_mm / 1000.0
    m[2, 3] = z_mm / 1000.0
    return m


def make_axis_rotation_matrix(
    axis: str,
    x_mm: float,
    y_mm: float,
    z_mm: float,
) -> np.ndarray:
    """Build 4x4 placement matrix aligning local +Z extrusion axis along +X, +Y, or +Z."""
    m = np.eye(4, dtype=float)
    if axis == "+X":
        # local +Z -> world +X, local +X -> world -Z, local +Y -> world +Y
        m[:3, :3] = np.array([
            [0.0, 0.0, 1.0],
            [0.0, 1.0, 0.0],
            [-1.0, 0.0, 0.0],
        ])
    elif axis == "+Y":
        # local +Z -> world +Y, local +X -> world +X, local +Y -> world -Z
        m[:3, :3] = np.array([
            [1.0, 0.0, 0.0],
            [0.0, 0.0, 1.0],
            [0.0, -1.0, 0.0],
        ])
    elif axis == "+Z":
        m[:3, :3] = np.eye(3)
    else:
        raise ValueError(f"Unsupported extrusion axis: {axis}")
    m[0, 3] = x_mm / 1000.0
    m[1, 3] = y_mm / 1000.0
    m[2, 3] = z_mm / 1000.0
    return m


def make_box_rep(
    model: ifcopenshell.file,
    body_ctx: ifcopenshell.entity_instance,
    xdim_mm: float,
    ydim_mm: float,
    height_mm: float,
) -> ifcopenshell.entity_instance:
    """Create a centred rectangular extrusion (2D profile in local XY, extruded +Z)."""
    profile = model.createIfcRectangleProfileDef(
        "AREA", None, None, float(xdim_mm), float(ydim_mm)
    )
    direction = model.createIfcDirection((0.0, 0.0, 1.0))
    solid = model.createIfcExtrudedAreaSolid(profile, None, direction, float(height_mm))
    return model.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])


def make_cylinder_rep(
    model: ifcopenshell.file,
    body_ctx: ifcopenshell.entity_instance,
    radius_mm: float,
    length_mm: float,
) -> ifcopenshell.entity_instance:
    """Create a circular extrusion (2D circle profile in local XY, extruded +Z)."""
    profile = model.createIfcCircleProfileDef("AREA", None, None, float(radius_mm))
    direction = model.createIfcDirection((0.0, 0.0, 1.0))
    solid = model.createIfcExtrudedAreaSolid(profile, None, direction, float(length_mm))
    return model.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", [solid])


def create_element(
    model: ifcopenshell.file,
    ifc_class: str,
    name: str,
    predefined_type: Optional[str],
    object_type: Optional[str],
    tag: Optional[str],
    rep: ifcopenshell.entity_instance,
    matrix: np.ndarray,
    pset_name: Optional[str] = None,
    pset_props: Optional[Dict[str, object]] = None,
) -> ifcopenshell.entity_instance:
    """Instantiate an IFC4 element with deterministic GUID, geometry, placement, and Pset."""
    elem = ifcopenshell.api.root.create_entity(
        model, ifc_class=ifc_class, name=name, predefined_type=predefined_type
    )
    elem.GlobalId = deterministic_guid(f"{ifc_class}::{name}")
    if object_type is not None:
        elem.ObjectType = object_type
    if tag is not None and hasattr(elem, "Tag"):
        elem.Tag = tag
    ifcopenshell.api.geometry.assign_representation(model, product=elem, representation=rep)
    ifcopenshell.api.geometry.edit_object_placement(model, product=elem, matrix=matrix)
    if pset_name and pset_props:
        pset = ifcopenshell.api.pset.add_pset(model, product=elem, name=pset_name)
        pset.GlobalId = deterministic_guid(f"Pset::{name}::{pset_name}")
        ifcopenshell.api.pset.edit_pset(model, pset=pset, properties=pset_props)
    return elem


def build_ceiling_sprinklers() -> List[Tuple[str, float, float]]:
    """Generate the 63 ceiling pendent sprinkler head coordinates per F-101."""
    heads: List[Tuple[str, float, float]] = []
    idx = 1
    for j in range(7):
        y = 1500.0 + j * 3000.0
        for i in range(9):
            x = 1500.0 + i * 3000.0
            # Two heads on Y=16500 fall on column corners and are nudged clear per F-101:
            # - (16500, 16500) sits at SW corner of COL-B2 [16500..17100, 16500..17100] -> X=16425
            # - (25500, 16500) sits at SE corner of COL-C2 [24900..25500, 16500..17100] -> Y=16425
            if abs(x - 16500.0) < 1.0 and abs(y - 16500.0) < 1.0:
                x = 16425.0
            elif abs(x - 25500.0) < 1.0 and abs(y - 16500.0) < 1.0:
                y = 16425.0
            heads.append((f"SPK-C{idx:02d}", x, y))
            idx += 1
    return heads


def build_model() -> ifcopenshell.file:
    """Build the complete coordinated Data Hall 1 IFC4 model."""
    model = ifcopenshell.api.project.create_file(version="IFC4")

    # Project & Millimetre Units
    project = ifcopenshell.api.root.create_entity(
        model, ifc_class="IfcProject", name="Meridian Data Center - Phase 1"
    )
    project.GlobalId = deterministic_guid("IfcProject::MDC-2026-014")
    project.Description = "Data Hall 1 (hall_seed000_d000) Coordinated MEP Model"
    ifcopenshell.api.unit.assign_unit(
        model, length={"is_metric": True, "raw": "MILLIMETRES"}
    )

    # Geometric Representation Contexts
    model_ctx = ifcopenshell.api.context.add_context(model, context_type="Model")
    body_ctx = ifcopenshell.api.context.add_context(
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model_ctx,
    )

    # Prescribed Spatial Structure: IfcProject -> IfcSite -> IfcBuilding -> IfcBuildingStorey
    site = ifcopenshell.api.root.create_entity(
        model, ifc_class="IfcSite", name="Meridian Data Center"
    )
    site.GlobalId = deterministic_guid("IfcSite::Meridian")

    building = ifcopenshell.api.root.create_entity(
        model, ifc_class="IfcBuilding", name="Phase 1"
    )
    building.GlobalId = deterministic_guid("IfcBuilding::Phase1")

    storey = ifcopenshell.api.root.create_entity(
        model, ifc_class="IfcBuildingStorey", name="Data Hall 1"
    )
    storey.GlobalId = deterministic_guid("IfcBuildingStorey::DataHall1")
    storey.Elevation = 0.0

    ifcopenshell.api.aggregate.assign_object(model, relating_object=project, products=[site])
    ifcopenshell.api.aggregate.assign_object(model, relating_object=site, products=[building])
    ifcopenshell.api.aggregate.assign_object(model, relating_object=building, products=[storey])

    # Hall metadata on storey
    hall_pset = ifcopenshell.api.pset.add_pset(model, product=storey, name="Pset_DCM_DataHall")
    hall_pset.GlobalId = deterministic_guid("Pset::DataHall1::Pset_DCM_DataHall")
    ifcopenshell.api.pset.edit_pset(
        model,
        pset=hall_pset,
        properties={
            "ProjectNo": "MDC-2026-014",
            "HallId": "hall_seed000_d000",
            "LengthMm": HALL_LENGTH_X,
            "WidthMm": HALL_WIDTH_Y,
            "ClearHeightMm": ELEV_MIN_CLEAR_HEIGHT,
            "SoffitElevationMm": ELEV_CEILING_SOFFIT,
            "StructuralSlabElevationMm": ELEV_STRUCTURAL_SLAB,
            "AccessFloorThicknessMm": ACCESS_FLOOR_THK,
            "TileGridMm": TILE_SIZE,
        },
    )

    all_products: List[ifcopenshell.entity_instance] = []

    # -----------------------------------------------------------------------
    # 1. Access Floor Panel (35 mm thick, top at FF = 0.0, Z = [-35, 0])
    # -----------------------------------------------------------------------
    af_rep = make_box_rep(model, body_ctx, HALL_LENGTH_X, HALL_WIDTH_Y, ACCESS_FLOOR_THK)
    af_mat = make_placement_matrix(HALL_LENGTH_X / 2.0, HALL_WIDTH_Y / 2.0, -ACCESS_FLOOR_THK)
    af_elem = create_element(
        model,
        ifc_class="IfcCovering",
        name="ACCESS-FLOOR-01",
        predefined_type="FLOORING",
        object_type="AccessFloor",
        tag="AF-01",
        rep=af_rep,
        matrix=af_mat,
        pset_name="Pset_DCM_AccessFloor",
        pset_props={
            "PanelThicknessMm": ACCESS_FLOOR_THK,
            "FinishedFloorElevationMm": ELEV_FINISHED_FLOOR,
            "StructuralSlabElevationMm": ELEV_STRUCTURAL_SLAB,
            "PlenumDepthMm": 865.0,
            "TileSizeMm": TILE_SIZE,
            "UnderFloorClearanceBelowPanelMm": UNDERFLOOR_CLEAR_BELOW_PANEL,
        },
    )
    all_products.append(af_elem)

    # -----------------------------------------------------------------------
    # 2. Structural Columns (6 columns, 600 x 600 x 3600 mm, Z = [0, 3600])
    # -----------------------------------------------------------------------
    for col_name, cx, cy in COLUMNS:
        col_rep = make_box_rep(model, body_ctx, COL_WIDTH, COL_DEPTH, COL_HEIGHT)
        col_elem = create_element(
            model,
            ifc_class="IfcColumn",
            name=col_name,
            predefined_type="COLUMN",
            object_type="StructuralColumn",
            tag=col_name,
            rep=col_rep,
            matrix=make_placement_matrix(cx, cy, 0.0),
            pset_name="Pset_DCM_Column",
            pset_props={
                "WidthMm": COL_WIDTH,
                "DepthMm": COL_DEPTH,
                "HeightMm": COL_HEIGHT,
                "CenterXMm": cx,
                "CenterYMm": cy,
            },
        )
        all_products.append(col_elem)

    # -----------------------------------------------------------------------
    # 3. Cabinet Rows (128 Racks) and In-Row CRAH Units (18 Units)
    # -----------------------------------------------------------------------
    bay_widths = {
        "C1": CAB_WIDTH_C1,
        "N1": CAB_WIDTH_N1,
        "CU": INROW_CRAH_WIDTH,
        "SP": 600.0,
        "OMIT600": 600.0,
    }

    for row_id, y_center, facing, sequence in ROW_SPECS:
        # Facing convention: local +Y = front. NORTH (+Y) -> 0 deg; SOUTH (-Y) -> 180 deg.
        rot_deg = 0.0 if facing == "NORTH" else 180.0
        y_sw = y_center - CAB_DEPTH / 2.0
        x_cur = ROW_START_X
        rack_idx = 1
        crah_idx = 1

        for token, count in sequence:
            for _ in range(count):
                if token == "CA":
                    x_cur = CROSS_AISLE_EAST_X
                    continue

                w = bay_widths[token]
                cx = x_cur + w / 2.0
                tile = tile_address(x_cur, y_sw)

                if token in ("C1", "N1"):
                    tag = f"RACK-{row_id}{rack_idx:02d}"
                    rep = make_box_rep(model, body_ctx, w, CAB_DEPTH, CAB_HEIGHT)
                    rack_elem = create_element(
                        model,
                        ifc_class="IfcFurniture",
                        name=tag,
                        predefined_type="USERDEFINED",
                        object_type="Rack",
                        tag=tag,
                        rep=rep,
                        matrix=make_placement_matrix(cx, y_center, 0.0, rot_deg),
                        pset_name="Pset_DCM_Rack",
                        pset_props={
                            "Row": row_id,
                            "CabinetType": token,
                            "WidthMm": w,
                            "DepthMm": CAB_DEPTH,
                            "HeightMm": CAB_HEIGHT,
                            "RU": CAB_RU,
                            "PowerKw": CAB_KW,
                            "LoadKg": CAB_LOAD_KG,
                            "Facing": facing,
                            "TileAddress": tile,
                        },
                    )
                    all_products.append(rack_elem)
                    rack_idx += 1

                elif token == "CU":
                    tag = f"CRAH-{row_id}{crah_idx:02d}"
                    rep_crah = make_box_rep(
                        model, body_ctx, INROW_CRAH_WIDTH, INROW_CRAH_DEPTH, INROW_CRAH_HEIGHT
                    )
                    crah_elem = create_element(
                        model,
                        ifc_class="IfcUnitaryEquipment",
                        name=tag,
                        predefined_type="AIRHANDLER",
                        object_type="CRAH",
                        tag=tag,
                        rep=rep_crah,
                        matrix=make_placement_matrix(cx, y_center, 0.0, rot_deg),
                        pset_name="Pset_DCM_CRAH",
                        pset_props={
                            "Placement": "IN_ROW",
                            "Row": row_id,
                            "WidthMm": INROW_CRAH_WIDTH,
                            "DepthMm": INROW_CRAH_DEPTH,
                            "HeightMm": INROW_CRAH_HEIGHT,
                            "CapacityKw": INROW_CRAH_KW,
                            "AirflowM3h": INROW_CRAH_AIRFLOW,
                            "Facing": facing,
                            "Service": "CHILLED WATER, DN50",
                            "ServiceClearanceMm": 914.0,
                            "TileAddress": tile,
                        },
                    )
                    all_products.append(crah_elem)
                    crah_idx += 1

                # SP (spare position) and OMIT600 (structural column bay) are intentionally empty
                x_cur += w

    # -----------------------------------------------------------------------
    # 4. Perimeter CRAH Units (4 Units: CRAH-01 .. CRAH-04)
    # -----------------------------------------------------------------------
    for tag, x_sw, y_sw, tile in PERIM_CRAHS:
        cx = x_sw + PERIM_CRAH_W / 2.0
        cy = y_sw + PERIM_CRAH_D / 2.0
        rep_perim_crah = make_box_rep(model, body_ctx, PERIM_CRAH_W, PERIM_CRAH_D, PERIM_CRAH_H)
        crah_elem = create_element(
            model,
            ifc_class="IfcUnitaryEquipment",
            name=tag,
            predefined_type="AIRHANDLER",
            object_type="CRAH",
            tag=tag,
            rep=rep_perim_crah,
            matrix=make_placement_matrix(cx, cy, 0.0, 0.0),  # NORTH = +Y
            pset_name="Pset_DCM_CRAH",
            pset_props={
                "Placement": "PERIMETER",
                "Row": "PERIMETER",
                "WidthMm": PERIM_CRAH_W,
                "DepthMm": PERIM_CRAH_D,
                "HeightMm": PERIM_CRAH_H,
                "CapacityKw": PERIM_CRAH_KW,
                "AirflowM3h": PERIM_CRAH_AIRFLOW,
                "Facing": "NORTH",
                "Service": "CHILLED WATER, DN100",
                "TileAddress": tile,
            },
        )
        all_products.append(crah_elem)

    # -----------------------------------------------------------------------
    # 5. Power Distribution Units (6 Units: PDU-01 .. PDU-06)
    # -----------------------------------------------------------------------
    for tag, serves_row, x_sw, y_sw, facing, tile in PDUS:
        rot_deg = 0.0 if facing == "NORTH" else 180.0
        cx = x_sw + PDU_W / 2.0
        cy = y_sw + PDU_D / 2.0
        rep_pdu = make_box_rep(model, body_ctx, PDU_W, PDU_D, PDU_H)
        pdu_elem = create_element(
            model,
            ifc_class="IfcElectricDistributionBoard",
            name=tag,
            predefined_type="DISTRIBUTIONBOARD",
            object_type="PDU",
            tag=tag,
            rep=rep_pdu,
            matrix=make_placement_matrix(cx, cy, 0.0, rot_deg),
            pset_name="Pset_DCM_PDU",
            pset_props={
                "ServesRow": serves_row,
                "RatingKva": PDU_KVA,
                "WidthMm": PDU_W,
                "DepthMm": PDU_D,
                "HeightMm": PDU_H,
                "Facing": facing,
                "WorkingSpaceMm": PDU_WORK_SPACE,
                "DedicatedSpaceAboveMm": PDU_DEDICATED_SPACE,
                "TileAddress": tile,
            },
        )
        all_products.append(pdu_elem)

    # -----------------------------------------------------------------------
    # 6. Cold-Aisle Containment (CAC-BC and CAC-DE: 4 Roof Panels + 8 End Doors)
    # -----------------------------------------------------------------------
    for cac_tag, contains_rows, y_center in CAC_AISLES:
        for side, x0, x1 in CAC_ROOF_X_SPANS:
            length_x = x1 - x0
            cx = (x0 + x1) / 2.0
            roof_name = f"{cac_tag}-ROOF-{side}"
            roof_rep = make_box_rep(model, body_ctx, length_x, CAC_ROOF_WIDTH, CAC_ROOF_THK)
            roof_elem = create_element(
                model,
                ifc_class="IfcCovering",
                name=roof_name,
                predefined_type="ROOFING",
                object_type="ContainmentRoof",
                tag=roof_name,
                rep=roof_rep,
                matrix=make_placement_matrix(cx, y_center, CAC_ROOF_UNDERSIDE),
                pset_name="Pset_DCM_Containment",
                pset_props={
                    "ContainmentTag": cac_tag,
                    "ContainsRows": contains_rows,
                    "ComponentType": "RoofPanel",
                    "WidthMm": CAC_ROOF_WIDTH,
                    "ThicknessMm": CAC_ROOF_THK,
                    "UndersideElevationMm": CAC_ROOF_UNDERSIDE,
                    "LengthMm": length_x,
                },
            )
            all_products.append(roof_elem)

        for door_num, x0, x1 in CAC_DOOR_X_SPANS:
            cx = (x0 + x1) / 2.0
            door_name = f"{cac_tag}-DOOR-{door_num:02d}"
            rep_door = make_box_rep(model, body_ctx, CAC_DOOR_THK, CAC_ROOF_WIDTH, CAC_DOOR_HEIGHT)
            door_elem = create_element(
                model,
                ifc_class="IfcDoor",
                name=door_name,
                predefined_type="DOOR",
                object_type="ContainmentDoor",
                tag=door_name,
                rep=rep_door,
                matrix=make_placement_matrix(cx, y_center, 0.0),
                pset_name="Pset_DCM_Containment",
                pset_props={
                    "ContainmentTag": cac_tag,
                    "ContainsRows": contains_rows,
                    "ComponentType": "EndDoor",
                    "ThicknessMm": CAC_DOOR_THK,
                    "WidthMm": CAC_ROOF_WIDTH,
                    "HeightMm": CAC_DOOR_HEIGHT,
                },
            )
            all_products.append(door_elem)

    # -----------------------------------------------------------------------
    # 7. Sprinkler Heads (63 Ceiling Pendent + 16 In-Aisle Pendent = 79 Heads)
    # -----------------------------------------------------------------------
    for spk_name, sx, sy in build_ceiling_sprinklers():
        rep_ceil_spk = make_cylinder_rep(model, body_ctx, SPK_RADIUS, SPRINKLER_DROP)
        spk_elem = create_element(
            model,
            ifc_class="IfcFireSuppressionTerminal",
            name=spk_name,
            predefined_type="SPRINKLER",
            object_type="CeilingSprinkler",
            tag=spk_name,
            rep=rep_ceil_spk,
            matrix=make_placement_matrix(sx, sy, ELEV_CEILING_DEFLECTOR),
            pset_name="Pset_DCM_Sprinkler",
            pset_props={
                "HeadType": "PENDENT_CEILING",
                "DeflectorElevationMm": ELEV_CEILING_DEFLECTOR,
                "RequiredClearBelowMm": SPRINKLER_STANDOFF,
                "CenterXMm": sx,
                "CenterYMm": sy,
            },
        )
        all_products.append(spk_elem)

    in_aisle_drop = CAC_ROOF_UNDERSIDE - IN_AISLE_DEFLECTOR_Z  # 110.0 mm
    aisle_idx = 1
    for cac_tag, _, y_center in CAC_AISLES:
        for sx in IN_AISLE_X_POSITIONS:
            spk_name = f"SPK-A{aisle_idx:02d}"
            rep_aisle_spk = make_cylinder_rep(model, body_ctx, SPK_RADIUS, in_aisle_drop)
            spk_elem = create_element(
                model,
                ifc_class="IfcFireSuppressionTerminal",
                name=spk_name,
                predefined_type="SPRINKLER",
                object_type="InAisleSprinkler",
                tag=spk_name,
                rep=rep_aisle_spk,
                matrix=make_placement_matrix(sx, y_center, IN_AISLE_DEFLECTOR_Z),
                pset_name="Pset_DCM_Sprinkler",
                pset_props={
                    "HeadType": "PENDENT_IN_AISLE",
                    "ContainmentTag": cac_tag,
                    "DeflectorElevationMm": IN_AISLE_DEFLECTOR_Z,
                    "RequiredClearBelowMm": SPRINKLER_STANDOFF,
                    "CenterXMm": sx,
                    "CenterYMm": y_center,
                },
            )
            all_products.append(spk_elem)
            aisle_idx += 1

    # -----------------------------------------------------------------------
    # 8. Coordinated MEP Routing — Straight Axis-Aligned Segments
    # -----------------------------------------------------------------------
    # Helper for rectangular horizontal segments (Tray & Busway)
    def add_rect_segment(
        ifc_class: str,
        predefined_type: str,
        object_type: str,
        service_tag: str,
        service_name: str,
        seg_name: str,
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        z_bot: float,
        height: float,
        zone: str,
        axis_dir: str,
        extra_props: Optional[Dict[str, object]] = None,
    ) -> ifcopenshell.entity_instance:
        dx = x1 - x0
        dy = y1 - y0
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        length = dx if axis_dir == "X" else dy
        width = dy if axis_dir == "X" else dx
        rep = make_box_rep(model, body_ctx, dx, dy, height)
        props: Dict[str, object] = {
            "ServiceTag": service_tag,
            "Service": service_name,
            "Zone": zone,
            "Axis": axis_dir,
            "WidthMm": width,
            "HeightMm": height,
            "LengthMm": length,
            "BottomElevationMm": z_bot,
            "TopElevationMm": z_bot + height,
            "CenterElevationMm": z_bot + height / 2.0,
        }
        if extra_props:
            props.update(extra_props)
        return create_element(
            model,
            ifc_class=ifc_class,
            name=seg_name,
            predefined_type=predefined_type,
            object_type=object_type,
            tag=seg_name,
            rep=rep,
            matrix=make_placement_matrix(cx, cy, z_bot),
            pset_name="Pset_DCM_Pathway",
            pset_props=props,
        )

    # Helper for cylindrical horizontal pipe segments (CHW)
    def add_pipe_segment(
        seg_name: str,
        axis: str,
        start_x: float,
        start_y: float,
        z_center: float,
        length: float,
        zone: str,
    ) -> ifcopenshell.entity_instance:
        rep = make_cylinder_rep(model, body_ctx, CHW_RADIUS, length)
        mat = make_axis_rotation_matrix(axis, start_x, start_y, z_center)
        props: Dict[str, object] = {
            "ServiceTag": "CHW-1",
            "Service": "CHILLED_WATER",
            "Zone": zone,
            "Axis": axis.lstrip("+"),
            "NominalSize": "DN100",
            "BareOuterDiameterMm": CHW_BARE_OD,
            "InsulationThicknessMm": CHW_INSUL_THK,
            "JacketOuterDiameterMm": CHW_JACKET_OD,
            "LengthMm": length,
            "BottomElevationMm": z_center - CHW_RADIUS,
            "TopElevationMm": z_center + CHW_RADIUS,
            "CenterElevationMm": z_center,
        }
        return create_element(
            model,
            ifc_class="IfcPipeSegment",
            name=seg_name,
            predefined_type="RIGIDSEGMENT",
            object_type="CHWPipe",
            tag=seg_name,
            rep=rep,
            matrix=mat,
            pset_name="Pset_DCM_Pathway",
            pset_props=props,
        )

    # 8A. Power Busway (BW-1) — OVERHEAD at Z = [2650.0, 2797.0]
    #     3 shared hot-aisle headers (Y = 4500 [A+B], Y = 9900 [C+D], Y = 15300 [E+F])
    #     connected by a west-service-strip N-S trunk at X = 1700.0 (flush 0.0 mm butt joints).
    bw_half = BUSWAY_W / 2.0  # 64.0 mm
    bw_trunk_x = 1700.0
    bw_segments: List[ifcopenshell.entity_instance] = [
        # Entry + C-D hot aisle header (X = 0 .. 17200, Y = 9900)
        add_rect_segment(
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", "BW-1", "POWER",
            "BW-1-HDR-CD", 0.0, 17200.0, 9900.0 - bw_half, 9900.0 + bw_half,
            BUSWAY_Z_BOT, BUSWAY_H, "OVERHEAD", "X", {"MaxSupportSpacingMm": 1500.0},
        ),
        # South trunk in west service strip (X = 1700, Y = 4500-64 .. 9900-64)
        add_rect_segment(
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", "BW-1", "POWER",
            "BW-1-TRK-S", bw_trunk_x - bw_half, bw_trunk_x + bw_half,
            4500.0 - bw_half, 9900.0 - bw_half,
            BUSWAY_Z_BOT, BUSWAY_H, "OVERHEAD", "Y", {"MaxSupportSpacingMm": 1500.0},
        ),
        # A-B hot aisle header (X = 1764 .. 17200, Y = 4500)
        add_rect_segment(
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", "BW-1", "POWER",
            "BW-1-HDR-AB", bw_trunk_x + bw_half, 17200.0,
            4500.0 - bw_half, 4500.0 + bw_half,
            BUSWAY_Z_BOT, BUSWAY_H, "OVERHEAD", "X", {"MaxSupportSpacingMm": 1500.0},
        ),
        # North trunk in west service strip (X = 1700, Y = 9900+64 .. 15300+64)
        add_rect_segment(
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", "BW-1", "POWER",
            "BW-1-TRK-N", bw_trunk_x - bw_half, bw_trunk_x + bw_half,
            9900.0 + bw_half, 15300.0 + bw_half,
            BUSWAY_Z_BOT, BUSWAY_H, "OVERHEAD", "Y", {"MaxSupportSpacingMm": 1500.0},
        ),
        # E-F hot aisle header (X = 1764 .. 18000, Y = 15300)
        add_rect_segment(
            "IfcCableSegment", "BUSBARSEGMENT", "Busway", "BW-1", "POWER",
            "BW-1-HDR-EF", bw_trunk_x + bw_half, 18000.0,
            15300.0 - bw_half, 15300.0 + bw_half,
            BUSWAY_Z_BOT, BUSWAY_H, "OVERHEAD", "X", {"MaxSupportSpacingMm": 1500.0},
        ),
    ]
    all_products.extend(bw_segments)

    # 8B. Telecom Cable Tray (CT-1) — UNDER-FLOOR PLENUM at Z = [-200.0, -73.0]
    #     3 shared hot-aisle headers (Y = 4500 [A+B], Y = 9900 [C+D], Y = 15300 [E+F])
    #     connected by a west-service-strip N-S trunk at X = 1400.0 (X in [1058.5, 1741.5]).
    #     Vertical separation to overhead busway = 2723.0 mm (>> 300 mm ANSI/TIA-942).
    ct_half = TRAY_W / 2.0  # 341.5 mm
    ct_trunk_x = 1400.0
    ct_segments: List[ifcopenshell.entity_instance] = [
        # Entry + C-D hot aisle header (X = 0 .. 17200, Y = 9900)
        add_rect_segment(
            "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray", "CT-1", "TELECOM",
            "CT-1-HDR-CD", 0.0, 17200.0, 9900.0 - ct_half, 9900.0 + ct_half,
            TRAY_Z_BOT, TRAY_H, "UNDERFLOOR_PLENUM", "X", {"MinSeparationFromPowerMm": 300.0},
        ),
        # South trunk in west service strip (X = 1400, Y = 4500-341.5 .. 9900-341.5)
        add_rect_segment(
            "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray", "CT-1", "TELECOM",
            "CT-1-TRK-S", ct_trunk_x - ct_half, ct_trunk_x + ct_half,
            4500.0 - ct_half, 9900.0 - ct_half,
            TRAY_Z_BOT, TRAY_H, "UNDERFLOOR_PLENUM", "Y", {"MinSeparationFromPowerMm": 300.0},
        ),
        # A-B hot aisle header (X = 1741.5 .. 17200, Y = 4500)
        add_rect_segment(
            "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray", "CT-1", "TELECOM",
            "CT-1-HDR-AB", ct_trunk_x + ct_half, 17200.0,
            4500.0 - ct_half, 4500.0 + ct_half,
            TRAY_Z_BOT, TRAY_H, "UNDERFLOOR_PLENUM", "X", {"MinSeparationFromPowerMm": 300.0},
        ),
        # North trunk in west service strip (X = 1400, Y = 9900+341.5 .. 15300+341.5)
        add_rect_segment(
            "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray", "CT-1", "TELECOM",
            "CT-1-TRK-N", ct_trunk_x - ct_half, ct_trunk_x + ct_half,
            9900.0 + ct_half, 15300.0 + ct_half,
            TRAY_Z_BOT, TRAY_H, "UNDERFLOOR_PLENUM", "Y", {"MinSeparationFromPowerMm": 300.0},
        ),
        # E-F hot aisle header (X = 1741.5 .. 18000, Y = 15300)
        add_rect_segment(
            "IfcCableCarrierSegment", "CABLELADDERSEGMENT", "CableTray", "CT-1", "TELECOM",
            "CT-1-HDR-EF", ct_trunk_x + ct_half, 18000.0,
            15300.0 - ct_half, 15300.0 + ct_half,
            TRAY_Z_BOT, TRAY_H, "UNDERFLOOR_PLENUM", "X", {"MinSeparationFromPowerMm": 300.0},
        ),
    ]
    all_products.extend(ct_segments)

    # 8C. Chilled Water (CHW-1) — UNDER-FLOOR PLENUM at Z_center = -500.0 mm
    #     OD = 168.3 mm (ASTM C585 jacketed DN100), Z = [-584.15, -415.85] (215.85 mm below tray).
    #     4 headers off west-service-strip trunk at X = 1700.0:
    #       - Y = 1700.0 (X = 1784..25200): serves Perimeter CRAH-01..04 & Row A
    #       - Y = 7200.0 (X = 1784..17200): serves Row B & Row C + their in-row CRAHs
    #       - Y = 12600.0 (X = 1784..17200): serves Row D & Row E + their in-row CRAHs
    #       - Y = 15800.0 (X = 1784..18000): serves Row F + its in-row CRAHs (clear of cols)
    #     Butt joints at X = 1700 ± 84.0 mm (0.15 mm nominal / 0.0 mm tessellated contact, << 2 mm).
    chw_trunk_x = 1700.0
    chw_butt = CHW_RADIUS - 0.15  # 84.0 mm
    chw_segments: List[ifcopenshell.entity_instance] = [
        # Entry stub from (0, 9900) to west side of trunk (1616.0, 9900)
        add_pipe_segment(
            "CHW-1-ENTRY", "+X", 0.0, ENTRY_Y, CHW_Z_CENTER,
            chw_trunk_x - chw_butt, "UNDERFLOOR_PLENUM",
        ),
        # West-strip N-S trunk at X = 1700.0 from Y = 1700 - 84.15 to Y = 15800 + 84.15
        add_pipe_segment(
            "CHW-1-TRK", "+Y", chw_trunk_x, 1700.0 - CHW_RADIUS, CHW_Z_CENTER,
            (15800.0 + CHW_RADIUS) - (1700.0 - CHW_RADIUS), "UNDERFLOOR_PLENUM",
        ),
        # Header 1: South gallery (Y = 1700, X = 1784 .. 25200) -> CRAH-01..04 + Row A
        add_pipe_segment(
            "CHW-1-HDR-PERIM-A", "+X", chw_trunk_x + chw_butt, 1700.0, CHW_Z_CENTER,
            25200.0 - (chw_trunk_x + chw_butt), "UNDERFLOOR_PLENUM",
        ),
        # Header 2: Cold aisle BC (Y = 7200, X = 1784 .. 17200) -> Rows B & C
        add_pipe_segment(
            "CHW-1-HDR-BC", "+X", chw_trunk_x + chw_butt, 7200.0, CHW_Z_CENTER,
            17200.0 - (chw_trunk_x + chw_butt), "UNDERFLOOR_PLENUM",
        ),
        # Header 3: Cold aisle DE (Y = 12600, X = 1784 .. 17200) -> Rows D & E
        add_pipe_segment(
            "CHW-1-HDR-DE", "+X", chw_trunk_x + chw_butt, 12600.0, CHW_Z_CENTER,
            17200.0 - (chw_trunk_x + chw_butt), "UNDERFLOOR_PLENUM",
        ),
        # Header 4: Row F south header (Y = 15800, X = 1784 .. 18000) -> Row F
        add_pipe_segment(
            "CHW-1-HDR-F", "+X", chw_trunk_x + chw_butt, 15800.0, CHW_Z_CENTER,
            18000.0 - (chw_trunk_x + chw_butt), "UNDERFLOOR_PLENUM",
        ),
    ]
    all_products.extend(chw_segments)

    # -----------------------------------------------------------------------
    # 9. Spatial Containment & Distribution Systems
    # -----------------------------------------------------------------------
    ifcopenshell.api.spatial.assign_container(
        model, relating_structure=storey, products=all_products
    )

    sys_bw = ifcopenshell.api.system.add_system(model, ifc_class="IfcDistributionSystem")
    sys_bw.GlobalId = deterministic_guid("IfcDistributionSystem::BW-1")
    sys_bw.Name = "Power Busway (BW-1)"
    sys_bw.PredefinedType = "ELECTRICAL"
    sys_bw.ObjectType = "Busway"
    ifcopenshell.api.system.assign_system(model, products=bw_segments, system=sys_bw)

    sys_ct = ifcopenshell.api.system.add_system(model, ifc_class="IfcDistributionSystem")
    sys_ct.GlobalId = deterministic_guid("IfcDistributionSystem::CT-1")
    sys_ct.Name = "Telecom Cable Tray (CT-1)"
    sys_ct.PredefinedType = "DATA"
    sys_ct.ObjectType = "CableTray"
    ifcopenshell.api.system.assign_system(model, products=ct_segments, system=sys_ct)

    sys_chw = ifcopenshell.api.system.add_system(model, ifc_class="IfcDistributionSystem")
    sys_chw.GlobalId = deterministic_guid("IfcDistributionSystem::CHW-1")
    sys_chw.Name = "Chilled Water (CHW-1)"
    sys_chw.PredefinedType = "CHILLEDWATER"
    sys_chw.ObjectType = "CHWPipe"
    ifcopenshell.api.system.assign_system(model, products=chw_segments, system=sys_chw)

    return model


def main() -> None:
    default_out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model.ifc")
    out_path = sys.argv[1] if len(sys.argv) > 1 else default_out
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    model = build_model()
    model.write(out_path)


if __name__ == "__main__":
    main()
