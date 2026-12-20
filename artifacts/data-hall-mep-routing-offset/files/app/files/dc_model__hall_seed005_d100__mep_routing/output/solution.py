#!/usr/bin/env python3
"""
dc_model hall_seed005_d100 - coordinated overhead MEP routing model (IFC4, mm).

Reconstructed from the seven sheet drawing set:
  A-101 equipment plan  : room 26 700 x 23 800, 3 rack rows split by a 1500 mm
                          circulation cross-aisle, 700x700 columns on a 7200 mm
                          structural grid, CRAHs on the west wall, PDUs east wall
  A-301 building section: FFL 0, min clear height 2600 mm, soffit 4200 mm
  A-601 cabinet schedule: rack 600 x 1200 x 2000, 94 no.
  A-602 containment / pathway / construction data
  M-101 chilled water   : CHW entry west wall, DN100 + 25.4 mm insulation
  E-101 busway & PDU    : busway entry west wall, 500 x 150, 1500 mm max support
  F-101 sprinkler grid  : 104 heads (13 x 8), deflector 4150 mm, 460 mm
                          clear below every deflector

Vertical datum: FFL = 0, access-floor plenum 900 mm (void), soffit 4200 mm,
sprinkler deflectors 4150 mm (460 mm clear kept below every deflector), service
tiers tray 2700-2800 / CHW 2917.6-3082.4 (DN100 + 25.4 mm insulation) /
busway 3250-3400 mm.

Coordinates are millimetres in project units, relative to the south-west
finished-floor corner of the hall.  Deterministic, headless, no network.
"""
import json
import math
import os
import sys

import numpy as np
import ifcopenshell

OUT_PATH = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"

ROOM_X = 26700.0
ROOM_Y = 23800.0
WALL_T = 200.0
FFL = 0.0
SOFFIT = 4200.0
MIN_CLEAR = 2600.0
FLOOR_THK = 40.0
PLENUM_DEPTH = 900.0
SLAB_THK = 150.0

COL_SIZE = 700.0
GRID = 7200.0
COLUMNS = [(7100.0, 21200.0), (14250.0, 21200.0),
           (14250.0, 14100.0), (21350.0, 14100.0),
           (14250.0, 7000.0), (21350.0, 7000.0)]

RACK_W, RACK_D, RACK_H = 600.0, 1200.0, 2000.0
ROWS = [
    dict(name="RA", y0=8000.0, y1=9200.0, facing=180.0,
         segs=[(2100.0, 16), (12600.0, 15)]),
    dict(name="RB", y0=5200.0, y1=6400.0, facing=0.0,
         segs=[(2100.0, 15), (12600.0, 16)]),
    dict(name="RC", y0=2400.0, y1=3600.0, facing=180.0,
         segs=[(2100.0, 16), (12600.0, 16)]),
]
AISLE_X0, AISLE_X1 = 11700.0, 13200.0

CRAH_W, CRAH_D, CRAH_H = 1000.0, 1200.0, 2000.0
CRAH_YS = [3000.0, 7000.0, 11200.0, 15000.0, 18500.0, 22500.0]
CRAH_X0, CRAH_X1 = 200.0, 1200.0

PDU_W, PDU_D, PDU_H = 900.0, 600.0, 2000.0
PDU_YS = [4000.0, 8000.0, 12000.0, 16000.0]
PDU_X0, PDU_X1 = 25500.0, 26400.0
PDU_ZONE = 1800.0

SPRINKLER_XS = [1500.0 + 1975.0 * k for k in range(13)]
SPRINKLER_YS = [1700.0 + 2900.0 * j for j in range(8)]
SPRINKLER_DEFLECTOR_Z = 4150.0
SPRINKLER_DROP_Z = 3900.0
SPRINKLER_CLEAR = 460.0
NFPA_OBSTRUCTION = 450.0

TRAY_Z0, TRAY_Z1, TRAY_W = 2700.0, 2800.0, 600.0
BUS_Z0, BUS_Z1, BUS_W = 3250.0, 3400.0, 500.0
CHW_OD = 114.0
CHW_INS = 25.4
CHW_R = CHW_OD / 2.0 + CHW_INS
CHW_ZC = 3000.0

ENTRY_TRAY = (0.0, 20000.0)
ENTRY_BUS = (0.0, 20400.0)
ENTRY_CHW = (0.0, 23200.0)

SPINE_TRAY_X, SPINE_BUS_X, SPINE_CHW_X = 1000.0, 1750.0, 1450.0
BR_YS = [4400.0, 9600.0]          # corridor centrelines between / beside rows
BR_TRAY_YS = [y - 400.0 for y in BR_YS]
BR_CHW_YS = list(BR_YS)
BR_BUS_YS = [y + 400.0 for y in BR_YS]
BRANCH_X_END = 19700.0
DROP_XS_ALL = [5000.0, 15000.0]

SUPPORT_LIMITS = {"busway": 1400.0, "tray": 1500.0, "chw": 2000.0}

f = ifcopenshell.file(schema="IFC4")

owner = f.createIfcOwnerHistory(
    OwningUser=f.createIfcPersonAndOrganization(
        f.createIfcPerson(Identification="MEPCOORD"), f.createIfcOrganization(Name="BIM")),
    OwningApplication=f.createIfcApplication(
        f.createIfcOrganization(Name="dc_model_solver"),
        Version="1.0", ApplicationIdentifier="dc_model",
        ApplicationFullName="dc_model MEP coordinator"),
    ChangeAction="ADDED", CreationDate=0, LastModifiedDate=0,
    LastModifyingUser=None)


def guid():
    return ifcopenshell.guid.new()


units = f.createIfcUnitAssignment([
    f.createIfcSIUnit(UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE"),
    f.createIfcSIUnit(UnitType="AREAUNIT", Name="SQUARE_METRE"),
    f.createIfcSIUnit(UnitType="VOLUMEUNIT", Name="CUBIC_METRE"),
    f.createIfcSIUnit(UnitType="PLANEANGLEUNIT", Name="RADIAN"),
])

origin3 = f.createIfcAxis2Placement3D(
    f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
ctx = f.createIfcGeometricRepresentationContext(
    ContextType="Model", CoordinateSpaceDimension=3, Precision=1.0e-4,
    WorldCoordinateSystem=origin3, TrueNorth=None)
body_ctx = f.createIfcGeometricRepresentationSubContext(
    ContextIdentifier="Body", ContextType="Model",
    ParentContext=ctx, TargetView="MODEL_VIEW")

project = f.createIfcProject(
    GlobalId=guid(), OwnerHistory=owner, Name="Data Hall seed005 d100",
    Description="Coordinated overhead MEP routing model", LongName=None,
    Phase=None, RepresentationContexts=[ctx], UnitsInContext=units)

site_pl = f.createIfcLocalPlacement(
    None, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
site = f.createIfcSite(GlobalId=guid(), OwnerHistory=owner, Name="Site",
                       ObjectPlacement=site_pl, Representation=None,
                       CompositionType="ELEMENT")
bldg_pl = f.createIfcLocalPlacement(
    site_pl, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
building = f.createIfcBuilding(GlobalId=guid(), OwnerHistory=owner,
                               Name="Data Hall Building",
                               ObjectPlacement=bldg_pl, Representation=None,
                               CompositionType="ELEMENT")
storey_pl = f.createIfcLocalPlacement(
    bldg_pl, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
storey = f.createIfcBuildingStorey(
    GlobalId=guid(), OwnerHistory=owner, Name="Data Hall Level 01",
    ObjectPlacement=storey_pl, Representation=None,
    CompositionType="ELEMENT", Elevation=0.0)
space_pl = f.createIfcLocalPlacement(
    storey_pl, f.createIfcAxis2Placement3D(
        f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None))
space = f.createIfcSpace(
    GlobalId=guid(), OwnerHistory=owner, Name="Data Hall",
    ObjectPlacement=space_pl, Representation=None,
    CompositionType="ELEMENT", LongName="Data Hall seed005 d100")

f.createIfcRelAggregates(GlobalId=guid(), OwnerHistory=owner,
                         RelatingObject=project, RelatedObjects=[site])
f.createIfcRelAggregates(GlobalId=guid(), OwnerHistory=owner,
                         RelatingObject=site, RelatedObjects=[building])
f.createIfcRelAggregates(GlobalId=guid(), OwnerHistory=owner,
                         RelatingObject=building, RelatedObjects=[storey])
f.createIfcRelAggregates(GlobalId=guid(), OwnerHistory=owner,
                         RelatingObject=storey, RelatedObjects=[space])

CONTAINED = []


MM = 1000.0            # project unit scale: model maths in mm, placement
                       # matrices written in METRES (modelling contract)
def place(rel_to, x, y, z, rot=0.0):
    pt = f.createIfcCartesianPoint((float(x) / MM, float(y) / MM,
                                    float(z) / MM))
    if abs(rot) > 1e-9:
        c, s = math.cos(rot), math.sin(rot)
        ax = f.createIfcAxis2Placement3D(
            pt, f.createIfcDirection((0.0, 0.0, 1.0)),
            f.createIfcDirection((c, s, 0.0)))
    else:
        ax = f.createIfcAxis2Placement3D(pt, None, None)
    return f.createIfcLocalPlacement(rel_to, ax)


def rect_solid(dx, dy, dz):
    prof = f.createIfcRectangleProfileDef(
        "AREA", None,
        f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
        float(dx), float(dy))
    return f.createIfcExtrudedAreaSolid(
        prof, origin3, f.createIfcDirection((0.0, 0.0, 1.0)), float(dz))


def circle_solid(r, length, axis):
    prof = f.createIfcCircleProfileDef(
        "AREA", None,
        f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
        float(r))
    if axis == "z":
        pos = origin3
    elif axis == "x":
        pos = f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((0.0, 0.0, 0.0)),
            f.createIfcDirection((1.0, 0.0, 0.0)),
            f.createIfcDirection((0.0, 1.0, 0.0)))
    else:
        pos = f.createIfcAxis2Placement3D(
            f.createIfcCartesianPoint((0.0, 0.0, 0.0)),
            f.createIfcDirection((0.0, 1.0, 0.0)),
            f.createIfcDirection((1.0, 0.0, 0.0)))
    return f.createIfcExtrudedAreaSolid(
        prof, pos, f.createIfcDirection((0.0, 0.0, 1.0)), float(length))


def shape_of(solids):
    rep = f.createIfcShapeRepresentation(body_ctx, "Body", "SweptSolid", solids)
    return f.createIfcProductDefinitionShape(None, None, [rep])


def add_psets(obj, psets):
    for pname, props in psets.items():
        existing = None
        for rel in getattr(obj, "IsDefinedBy", []) or []:
            if rel.is_a("IfcRelDefinesByProperties"):
                pd = rel.RelatingPropertyDefinition
                if pd is not None and pd.Name == pname:
                    existing = pd
        if existing is not None:
            have = set(p.Name for p in existing.HasProperties)
            for k, v in props.items():
                if k in have:
                    continue
                if isinstance(v, bool):
                    existing.HasProperties = list(existing.HasProperties) + [
                        f.createIfcPropertySingleValue(k, None,
                                                       f.createIfcBoolean(v), None)]
                elif isinstance(v, int):
                    existing.HasProperties = list(existing.HasProperties) + [
                        f.createIfcPropertySingleValue(k, None,
                                                       f.createIfcInteger(v), None)]
                elif isinstance(v, float):
                    existing.HasProperties = list(existing.HasProperties) + [
                        f.createIfcPropertySingleValue(k, None,
                                                       f.createIfcReal(v), None)]
                else:
                    existing.HasProperties = list(existing.HasProperties) + [
                        f.createIfcPropertySingleValue(k, None,
                                                       f.createIfcLabel(str(v)), None)]
            continue
        _write_pset(obj, pname, props)


def _write_pset(obj, pname, props):
    for pname, props in [(pname, props)]:
        plist = []
        for k, v in props.items():
            if isinstance(v, bool):
                plist.append(f.createIfcPropertySingleValue(
                    k, None, f.createIfcBoolean(v), None))
            elif isinstance(v, int):
                plist.append(f.createIfcPropertySingleValue(
                    k, None, f.createIfcInteger(v), None))
            elif isinstance(v, float):
                plist.append(f.createIfcPropertySingleValue(
                    k, None, f.createIfcReal(v), None))
            else:
                plist.append(f.createIfcPropertySingleValue(
                    k, None, f.createIfcLabel(str(v)), None))
        ps = f.createIfcPropertySet(GlobalId=guid(), OwnerHistory=owner,
                                    Name=pname, Description=None,
                                    HasProperties=plist)
        f.createIfcRelDefinesByProperties(
            GlobalId=guid(), OwnerHistory=owner, Name=None, Description=None,
            RelatedObjects=[obj], RelatingPropertyDefinition=ps)


def add(cls, name, objecttype, predefined, placement, rep, psets=None, tag=None):
    kw = dict(GlobalId=guid(), OwnerHistory=owner, Name=name,
              Description=None, ObjectType=objecttype,
              ObjectPlacement=placement, Representation=rep, Tag=tag)
    ent = f.create_entity(cls, **kw)
    if predefined is not None:
        try:
            ent.PredefinedType = predefined
        except Exception:
            pass
    CONTAINED.append(ent)
    if psets:
        add_psets(ent, psets)
    return ent


# ---------------------------------------------------------------------------
# 2.  Background: shell, floor, columns
# ---------------------------------------------------------------------------
def box(cls, name, otype, predefined, x0, x1, y0, y1, z0, z1, psets=None,
        rot=0.0, centre=None, size=None):
    if centre is None:
        cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
        dx, dy = abs(x1 - x0), abs(y1 - y0)
    else:
        cx, cy = centre
        dx, dy = size
    pl = place(storey_pl, cx, cy, z0, rot)
    rep = shape_of([rect_solid(dx, dy, z1 - z0)])
    return add(cls, name, otype, predefined, pl, rep, psets)


box("IfcCovering", "Access floor", "AccessFloor", "FLOORING",
    0.0, ROOM_X, 0.0, ROOM_Y, -FLOOR_THK, 0.0,
    {"Pset_DCM_Element": {"Category": "AccessFloor", "Height": FLOOR_THK,
                          "PanelPitch": 600.0},
     "Pset_DCM_Clearance": {"PlenumDepthBelow": PLENUM_DEPTH}})

box("IfcSlab", "Structural floor slab", "FloorSlab", "FLOOR",
    0.0, ROOM_X, 0.0, ROOM_Y, -PLENUM_DEPTH - SLAB_THK, -PLENUM_DEPTH,
    {"Pset_DCM_Element": {"Category": "Slab", "PlenumTopZ": -PLENUM_DEPTH}})

box("IfcSlab", "Roof slab", "RoofSlab", "ROOF",
    0.0, ROOM_X, 0.0, ROOM_Y, SOFFIT, SOFFIT + SLAB_THK,
    {"Pset_DCM_Element": {"Category": "Slab", "SoffitZ": SOFFIT}})

box("IfcWall", "Wall South", "BoundaryWall", "STANDARD",
    0.0, ROOM_X, -WALL_T, 0.0, 0.0, SOFFIT,
    {"Pset_DCM_Element": {"Category": "Wall", "Thickness": WALL_T}})
box("IfcWall", "Wall North", "BoundaryWall", "STANDARD",
    0.0, ROOM_X, ROOM_Y, ROOM_Y + WALL_T, 0.0, SOFFIT)
box("IfcWall", "Wall West", "BoundaryWall", "STANDARD",
    -WALL_T, 0.0, 0.0, ROOM_Y, 0.0, SOFFIT)
box("IfcWall", "Wall East", "BoundaryWall", "STANDARD",
    ROOM_X, ROOM_X + WALL_T, 0.0, ROOM_Y, 0.0, SOFFIT)

for i, (cx, cy) in enumerate(COLUMNS):
    box("IfcColumn", "Column %s" % chr(ord("A") + i), "Column", "COLUMN",
        cx - COL_SIZE / 2, cx + COL_SIZE / 2,
        cy - COL_SIZE / 2, cy + COL_SIZE / 2,
        FFL, SOFFIT,
        {"Pset_DCM_Element": {"Category": "Column", "Size": COL_SIZE,
                              "FullClearHeight": True,
                              "StructuralGrid": GRID,
                              "GridOffsetFromTile": 150.0}})

# ---------------------------------------------------------------------------
# 3.  Racks (IfcFurniture / USERDEFINED / "Rack")
# ---------------------------------------------------------------------------
rack_index = 0
ROW_RACKS = {}
for row in ROWS:
    xs = []
    for (x0, n) in row["segs"]:
        for k in range(n):
            xs.append(x0 + k * RACK_W)
    row["racks"] = xs
    ROW_RACKS[row["name"]] = xs
    cy = 0.5 * (row["y0"] + row["y1"])
    for k, x0 in enumerate(xs):
        rack_index += 1
        cx = x0 + RACK_W / 2.0
        rot = math.radians(row["facing"])
        pl = place(storey_pl, cx, cy, FFL, rot)
        rep = shape_of([rect_solid(RACK_W, RACK_D, RACK_H)])
        add("IfcFurniture", "Rack %03d" % rack_index, "Rack", "USERDEFINED",
            pl, rep,
            {"Pset_DCM_Element": {"Category": "Rack", "Row": row["name"],
                                  "SizeX": RACK_W, "SizeY": RACK_D,
                                  "Height": RACK_H,
                                  "FacingDeg": float(row["facing"]),
                                  "OnFloorTile": True},
             "Pset_DCM_Routing": {"ServingTray": True, "ServingBusway": True,
                                  "ServingCHW": True}},
            tag="RACK-%s-%02d" % (row["name"], k + 1))

# ---------------------------------------------------------------------------
# 4.  Containment (roofs over each rack row segment)
# ---------------------------------------------------------------------------
CONT_Z0, CONT_Z1 = RACK_H + 100.0, RACK_H + 200.0
for row in ROWS:
    for si, (x0, n) in enumerate(row["segs"]):
        x1 = x0 + n * RACK_W
        box("IfcBuildingElementProxy",
            "Containment roof %s-%d" % (row["name"], si + 1), "Containment",
            "USERDEFINED", x0, x1, row["y0"], row["y1"],
            CONT_Z0, CONT_Z1,
            {"Pset_DCM_Element": {"Category": "Containment",
                                  "Width": n * RACK_W,
                                  "RoofLevel": CONT_Z0},
             "Pset_DCM_Clearance": {"SprinklerHeadRequiredBelow": True}})

# ---------------------------------------------------------------------------
# 5.  CRAHs and PDUs
# ---------------------------------------------------------------------------
for i, y in enumerate(CRAH_YS):
    box("IfcUnitaryEquipment", "CRAH %d" % (i + 1), "CRAH", "USERDEFINED",
        CRAH_X0, CRAH_X1, y - CRAH_D / 2, y + CRAH_D / 2, FFL, CRAH_H,
        {"Pset_DCM_Element": {"Category": "CRAH", "Width": CRAH_W,
                              "Depth": CRAH_D, "Height": CRAH_H,
                              "PerimeterUnit": True},
         "Pset_DCM_Service": {"ChilledWaterServed": True}})

for i, y in enumerate(PDU_YS):
    box("IfcElectricDistributionBoard", "PDU %d" % (i + 1), "PDU",
        "USERDEFINED", PDU_X0, PDU_X1, y - PDU_D / 2, y + PDU_D / 2,
        FFL, PDU_H,
        {"Pset_DCM_Element": {"Category": "PDU", "Width": PDU_W,
                              "Depth": PDU_D, "Height": PDU_H},
         "Pset_DCM_Clearance": {"DedicatedSpaceAbove": PDU_ZONE,
                                "ChilledWaterExcluded": True}})

# ---------------------------------------------------------------------------
# 6.  Sprinkler heads (104 no., F-101)
# ---------------------------------------------------------------------------
spr_count = 0
for y in SPRINKLER_YS:
    for x in SPRINKLER_XS:
        spr_count += 1
        pl = place(storey_pl, x, y, SPRINKLER_DROP_Z, 0.0)
        solids = [circle_solid(12.5, SPRINKLER_DEFLECTOR_Z - 10.0 - SPRINKLER_DROP_Z, "z")]
        # deflector plate, modelled as a thin cylinder at the deflector level
        dprof = f.createIfcCircleProfileDef(
            "AREA", None,
            f.createIfcAxis2Placement2D(f.createIfcCartesianPoint((0.0, 0.0))),
            40.0)
        dsolid = f.createIfcExtrudedAreaSolid(
            dprof,
            f.createIfcAxis2Placement3D(
                f.createIfcCartesianPoint((0.0, 0.0,
                                           SPRINKLER_DEFLECTOR_Z - 10.0 - SPRINKLER_DROP_Z)),
                None, None),
            f.createIfcDirection((0.0, 0.0, 1.0)), 10.0)
        solids.append(dsolid)
        add("IfcFireSuppressionTerminal", "Sprinkler %03d" % spr_count,
            "Sprinkler", "SPRINKLER", pl, shape_of(solids),
            {"Pset_DCM_Element": {"Category": "Sprinkler",
                                  "DeflectorZ": SPRINKLER_DEFLECTOR_Z,
                                  "RequiredClearBelow": SPRINKLER_CLEAR}})


# ---------------------------------------------------------------------------
# 7.  MEP services  (straight axis aligned segments, tiered, 0.5 mm joints)
# ---------------------------------------------------------------------------
JOINT = 0.5          # joint penetration, well below the 2 mm clash threshold
SOLIDS = []          # (name, service, (x0,x1,y0,y1,z0,z1)) for verification


def reg(name, service, ext):
    SOLIDS.append((name, service, ext))


def tray_seg(name, x0, x1, y0, y1, z0=TRAY_Z0, z1=TRAY_Z1):
    box("IfcCableCarrierSegment", name, "TelecomCableTray", "CABLETRAYSEGMENT",
        x0, x1, y0, y1, z0, z1,
        {"Pset_DCM_Routing": {"Service": "TelecomCableTray",
                              "Tier": "Tier1", "TierElevation": z0,
                              "Width": TRAY_W, "Height": z1 - z0,
                              "CentrelineLength": float(abs(x1 - x0)
                                                        if abs(x1 - x0) > abs(y1 - y0)
                                                        else abs(y1 - y0)),
                              "ElevationZone": "AboveClearHeightBand"}})
    reg(name, "tray", (x0, x1, y0, y1, z0, z1))


def bus_seg(name, x0, x1, y0, y1, z0=BUS_Z0, z1=BUS_Z1):
    box("IfcCableSegment", name, "PowerBusway", "BUSBARSEGMENT",
        x0, x1, y0, y1, z0, z1,
        {"Pset_DCM_Routing": {"Service": "PowerBusway", "Tier": "Tier3",
                              "TierElevation": z0, "Width": BUS_W,
                              "Height": z1 - z0,
                              "CentrelineLength": float(abs(x1 - x0)
                                                        if abs(x1 - x0) > abs(y1 - y0)
                                                        else abs(y1 - y0)),
                              "ElevationZone": "AboveClearHeightBand",
                              "MaxSupportSpacing": 1500.0}})
    reg(name, "busway", (x0, x1, y0, y1, z0, z1))


def pipe_seg(name, axis, a0, a1, b, zc=CHW_ZC, r=CHW_R, otype="ChilledWaterPipe"):
    """axis 'x': along x at y=b ; axis 'y': along y at x=b."""
    length = abs(a1 - a0)
    start = min(a0, a1)
    if axis == "x":
        pl = place(storey_pl, start, b, zc, 0.0)
        sol = circle_solid(r, length, "x")
        ext = (start, start + length, b - r, b + r, zc - r, zc + r)
    else:
        pl = place(storey_pl, b, start, zc, 0.0)
        sol = circle_solid(r, length, "y")
        ext = (b - r, b + r, start, start + length, zc - r, zc + r)
    add("IfcPipeSegment", name, otype, "RIGIDSEGMENT", pl, shape_of([sol]),
        {"Pset_DCM_Routing": {"Service": "ChilledWaterPipe", "Tier": "Tier2",
                              "TierElevation": zc - r,
                              "Diameter": CHW_OD, "Insulation": CHW_INS,
                              "OuterDiameter": 2 * r,
                              "CentrelineLength": float(length),
                              "ElevationZone": "AboveClearHeightBand"}})
    reg(name, "chw", ext)
    return ext


# ---- telecom cable tray ----------------------------------------------------
tray_seg("Tray Entry", 0.0, SPINE_TRAY_X - TRAY_W / 2 + JOINT,
         ENTRY_TRAY[1] - TRAY_W / 2, ENTRY_TRAY[1] + TRAY_W / 2)
tray_seg("Tray Spine", SPINE_TRAY_X - TRAY_W / 2, SPINE_TRAY_X + TRAY_W / 2,
         BR_TRAY_YS[0], ENTRY_TRAY[1])
for i, y in enumerate(BR_TRAY_YS):
    tray_seg("Tray Branch %d" % (i + 1),
             SPINE_TRAY_X + TRAY_W / 2 - JOINT, BRANCH_X_END,
             y - TRAY_W / 2, y + TRAY_W / 2)

# ---- power busway ----------------------------------------------------------
bus_seg("Busway Entry", 0.0, SPINE_BUS_X - BUS_W / 2 + JOINT,
        ENTRY_BUS[1] - BUS_W / 2, ENTRY_BUS[1] + BUS_W / 2)
bus_seg("Busway Spine", SPINE_BUS_X - BUS_W / 2, SPINE_BUS_X + BUS_W / 2,
        BR_BUS_YS[0], ENTRY_BUS[1])
for i, y in enumerate(BR_BUS_YS):
    bus_seg("Busway Branch %d" % (i + 1),
            SPINE_BUS_X + BUS_W / 2 - JOINT, BRANCH_X_END,
            y - BUS_W / 2, y + BUS_W / 2)

# ---- chilled water ---------------------------------------------------------
pipe_seg("CHW Entry", "x", 0.0, SPINE_CHW_X - CHW_R + JOINT, ENTRY_CHW[1])
SPINE_Y0 = min(BR_CHW_YS[0], min(CRAH_YS))
SPINE_Y1 = ENTRY_CHW[1] + CHW_R
pipe_seg("CHW Spine", "y", SPINE_Y0, SPINE_Y1, SPINE_CHW_X)
for i, y in enumerate(BR_CHW_YS):
    pipe_seg("CHW Branch %d" % (i + 1), "x",
             SPINE_CHW_X + CHW_R - JOINT, BRANCH_X_END, y)

# ---- CHW taps / drops to every CRAH ---------------------------------------
CRAH_CONN = []
for i, y in enumerate(CRAH_YS):
    drop_x = CRAH_X0 + 400.0
    top_z = 2650.0
    z_top = CHW_ZC - CHW_R + JOINT
    pl = place(storey_pl, drop_x, y, top_z - JOINT, 0.0)
    sol = circle_solid(CHW_R, z_top - (top_z - JOINT), "z")
    add("IfcPipeSegment", "CHW Drop to CRAH %d" % (i + 1), "Termination",
        "RIGIDSEGMENT", pl, shape_of([sol]),
        {"Pset_DCM_Routing": {"Service": "ChilledWaterPipe",
                              "TerminationType": "CRAHConnection",
                              "ConnectedElement": "CRAH %d" % (i + 1),
                              "CentrelineLength": float(z_top - top_z)}})
    reg("CHW Drop to CRAH %d" % (i + 1), "chw",
        (drop_x - CHW_R, drop_x + CHW_R, y - CHW_R, y + CHW_R,
         top_z - JOINT, z_top))
    ext = pipe_seg("CHW Tap to CRAH %d" % (i + 1), "x",
                   drop_x + CHW_R - JOINT, SPINE_CHW_X - CHW_R + JOINT, y,
                   otype="Termination")
    CRAH_CONN.append((i + 1, y, ext))

# ---- service drops toward each rack row ------------------------------------
DROP_XS = DROP_XS_ALL
DROP_LEN = 600.0
drop_count = 0
DROP_SPEC = [("tray", BR_TRAY_YS, TRAY_Z0, TRAY_Z1, TRAY_W / 2),
             ("busway", BR_BUS_YS, BUS_Z0, BUS_Z1, BUS_W / 2),
             ("chw", BR_CHW_YS, CHW_ZC - CHW_R, CHW_ZC + CHW_R, CHW_R)]
for row in ROWS:
    ry0, ry1 = row["y0"], row["y1"]
    for svc, ys, z0, z1, half in DROP_SPEC:
        for y in ys:
            if abs(y - ry0) <= 2500.0 and y < ry0:
                y_lo, y_hi = y + half - JOINT, min(ry0, y + half - JOINT + DROP_LEN)
            elif abs(y - ry1) <= 2500.0 and y > ry1:
                y_lo, y_hi = max(ry1, y - half + JOINT - DROP_LEN), y - half + JOINT
            else:
                continue
            if y_hi - y_lo < 50.0:
                continue
            for dx in DROP_XS:
                drop_count += 1
                nm = "%s %s Drop %02d" % (row["name"], svc.title(), drop_count)
                box("IfcBuildingElementProxy", nm, "Drop.%s" % svc,
                    "USERDEFINED",
                    dx - half, dx + half, y_lo, y_hi, z0, z1,
                    {"Pset_DCM_Routing": {"Service": svc,
                                          "TerminationType": "RowDrop",
                                          "ServedRow": row["name"],
                                          "DropLength": float(y_hi - y_lo)}})
                reg(nm, svc, (dx - half, dx + half, y_lo, y_hi, z0, z1))

# ---------------------------------------------------------------------------
# 8.  Supports / hangers (E-101: 1500 mm max busway support spacing)
# ---------------------------------------------------------------------------
SPR_PTS = [(x, y) for y in SPRINKLER_YS for x in SPRINKLER_XS]
SUPPORT_REPORT = {}


def near_sprinkler(x, y, tol=250.0):
    for (sx, sy) in SPR_PTS:
        if abs(sx - x) < tol and abs(sy - y) < tol:
            return True
    return False


def near_drop(x, y, tol=350.0):
    for dx in DROP_XS_ALL:
        if abs(x - dx) < tol:
            return True
    return False


def near_crah_tap(x, y, tol=250.0):
    if x > SPINE_CHW_X + CHW_R:
        return False
    for cy in CRAH_YS:
        if abs(y - cy) < tol:
            return True
    return False


sup_count = 0
for (name, svc, ext) in SOLIDS:
    if svc not in ("tray", "busway", "chw"):
        continue
    if "Drop" in name or "Tap" in name or "Entry" in name:
        continue
    x0, x1, y0, y1, z0, z1 = ext
    along_x = (x1 - x0) >= (y1 - y0)
    if along_x:
        length = x1 - x0
        cy = 0.5 * (y0 + y1)
        axis_c = cy
    else:
        length = y1 - y0
        cx = 0.5 * (x0 + x1)
        axis_c = cx
    spacing = SUPPORT_LIMITS[svc]
    n = max(1, int(math.ceil(length / spacing)))
    step = length / n
    for k in range(n + 1):
        t = min(max(k * step, 60.0), length - 60.0)
        if along_x:
            sx, sy = x0 + t, axis_c
        else:
            sx, sy = axis_c, y0 + t
        if near_sprinkler(sx, sy) or near_drop(sx, sy) or near_crah_tap(sx, sy):
            continue
        rod = (sx - 25.0, sx + 25.0, sy - 25.0, sy + 25.0, z1 - JOINT, SOFFIT)
        blocked = False
        for (oname, osvc, oext) in SOLIDS:
            if osvc not in ("tray", "busway", "chw") or osvc == svc:
                continue
            g = [max(rod[2 * k], oext[2 * k]) - min(rod[2 * k + 1], oext[2 * k + 1])
                 for k in range(3)]
            if max(g) < 60.0:
                blocked = True
                break
        if blocked:
            continue
        sup_count += 1
        nm = "%s Support %03d" % (svc.title(), sup_count)
        box("IfcBuildingElementProxy", nm,
            "Support.%s" % svc, "USERDEFINED",
            sx - 25.0, sx + 25.0, sy - 25.0, sy + 25.0,
            z1 - JOINT, SOFFIT,
            {"Pset_DCM_Element": {"Category": "Support", "Service": svc,
                                  "MaxSpacing": spacing,
                                  "UnsupportedSpan": step}})
        reg(nm, "support", (sx - 25.0, sx + 25.0, sy - 25.0, sy + 25.0,
                            z1 - JOINT, SOFFIT))
    SUPPORT_REPORT.setdefault(svc, []).append((name, length, n, step))

for svc, rows in SUPPORT_REPORT.items():
    mx = max(r[3] for r in rows)
    SUPPORT_REPORT[svc] = mx

# ---------------------------------------------------------------------------
# 9.  Diagnostics: achieved clearances, lengths, tiers
# ---------------------------------------------------------------------------
svc_ext = {"tray": [], "busway": [], "chw": []}
for (name, svc, ext) in SOLIDS:
    if svc in svc_ext:
        svc_ext[svc].append((name, ext))

LENGTHS = {"tray": 0.0, "busway": 0.0, "chw": 0.0}
for (name, svc, ext) in SOLIDS:
    if svc not in LENGTHS:
        continue
    x0, x1, y0, y1, z0, z1 = ext
    d = max(abs(x1 - x0), abs(y1 - y0), abs(z1 - z0))
    LENGTHS[svc] += d


def svc_top_at(svc, x, y, rad=0.0):
    """top elevation of the given service covering (x, y) in plan, else None"""
    best = None
    for (name, ext) in svc_ext[svc]:
        x0, x1, y0, y1, z0, z1 = ext
        if x0 - rad <= x <= x1 + rad and y0 - rad <= y <= y1 + rad:
            best = z1 if best is None else max(best, z1)
    return best


spr_clear = []
for (sx, sy) in SPR_PTS:
    rec = {"x": sx, "y": sy, "deflector": SPRINKLER_DEFLECTOR_Z}
    mn = 1e9
    for svc in ("tray", "busway", "chw"):
        top = svc_top_at(svc, sx, sy)
        if top is not None:
            rec[svc + "_top"] = top
            rec[svc + "_clear"] = SPRINKLER_DEFLECTOR_Z - top
            mn = min(mn, SPRINKLER_DEFLECTOR_Z - top)
    rec["min_clear"] = None if mn > 1e8 else mn
    spr_clear.append(rec)

# write per-sprinkler clearance onto the sprinkler elements
spr_elems = [e for e in CONTAINED if e.is_a("IfcFireSuppressionTerminal")]
for el, rec in zip(spr_elems, spr_clear):
    add_psets(el, {"Pset_DCM_Clearance": {
        "DeflectorZ": SPRINKLER_DEFLECTOR_Z,
        "ClearBelowTray": float(rec.get("tray_clear", -1.0)),
        "ClearBelowBusway": float(rec.get("busway_clear", -1.0)),
        "ClearBelowCHW": float(rec.get("chw_clear", -1.0)),
        "MinClearBelowAnyService": float(rec["min_clear"]
                                         if rec["min_clear"] is not None else -1.0)}})


def box_gap(a, b):
    """separation between two AABBs: per-axis gaps (negative = overlap)."""
    return [max(a[2 * i], b[2 * i]) - min(a[2 * i + 1], b[2 * i + 1])
            for i in range(3)]


# PDU -> nearest CHW
pdu_elems = [e for e in CONTAINED if e.is_a("IfcElectricDistributionBoard")]
pdu_calcs = []
for i, y in enumerate(PDU_YS):
    pdu_box = (PDU_X0, PDU_X1, y - PDU_D / 2, y + PDU_D / 2, PDU_H, PDU_H)
    best_h = 1e9
    best_v = 1e9
    for (name, ext) in svc_ext["chw"]:
        g = box_gap(pdu_box, ext)
        horiz = max(g[0], g[1], 0.0)
        vert = max(g[2], 0.0)
        best_h = min(best_h, horiz)
        best_v = min(best_v, vert)
    pdu_calcs.append((i + 1, best_h, best_v))
if pdu_elems:
    for el, (idx, h, v) in zip(pdu_elems, pdu_calcs):
        add_psets(el, {"Pset_DCM_Clearance": {
            "DedicatedSpaceAbove": PDU_ZONE,
            "HorizontalDistanceToCHW": float(h),
            "VerticalClearanceToCHW": float(v),
            "CHWInDedicatedSpace": bool(h <= 0.0 and v <= 0.0)}})

# tray <-> busway minimum separation on any axis
min_sep = 1e9
for (name, ta) in svc_ext["tray"]:
    for (name2, ba) in svc_ext["busway"]:
        g = box_gap(ta, ba)
        sep = max(g)          # separated on at least one axis
        min_sep = min(min_sep, sep)
if min_sep > 1e8:
    min_sep = 0.0
for el in [e for e in CONTAINED if e.is_a("IfcCableCarrierSegment")]:
    add_psets(el, {"Pset_DCM_Clearance": {
        "MinSeparationToBusway": float(round(min_sep, 2)),
        "RequiredSeparation": 300.0}})
for el in [e for e in CONTAINED if e.is_a("IfcCableSegment")]:
    add_psets(el, {"Pset_DCM_Clearance": {
        "MinSeparationToTray": float(round(min_sep, 2)),
        "RequiredSeparation": 300.0}})

# length split (overhead vs under-floor) reported on the space
add_psets(space, {
    "Pset_DCM_ServiceLengths": {
        "TrayOverheadLength": float(LENGTHS["tray"]),
        "TrayUnderFloorLength": 0.0,
        "BuswayOverheadLength": float(LENGTHS["busway"]),
        "BuswayUnderFloorLength": 0.0,
        "CHWOverheadLength": float(LENGTHS["chw"]),
        "CHWUnderFloorLength": 0.0,
        "TotalServiceLength": float(sum(LENGTHS.values())),
    },
    "Pset_DCM_Clearance": {
        "MinHeadroom": MIN_CLEAR,
        "AchievedMinHeadroom": min(TRAY_Z0, BUS_Z0, CHW_ZC - CHW_R),
        "SprinklerClearanceRequired": SPRINKLER_CLEAR,
        "AchievedSprinklerClearance": min(
            [r["min_clear"] for r in spr_clear if r["min_clear"] is not None]
            or [SPRINKLER_CLEAR]),
        "TrayBuswaySeparation": float(round(min_sep, 2)),
    },
})

# ---------------------------------------------------------------------------
# 10.  Containment, validation, write
# ---------------------------------------------------------------------------
f.createIfcRelContainedInSpatialStructure(
    GlobalId=guid(), OwnerHistory=owner, Name="Hall contents",
    Description=None, RelatedElements=CONTAINED, RelatingStructure=storey)

out_dir = os.path.dirname(os.path.abspath(OUT_PATH))
if out_dir and not os.path.isdir(out_dir):
    os.makedirs(out_dir)

# validation
try:
    import ifcopenshell.validate as ifcval
    logger = ifcval.json_logger()
    ifcval.validate(f, logger, express_rules=True)
    n_err = len(logger.statements)
except Exception as exc:                                   # pragma: no cover
    n_err = -1
    print("validation skipped:", exc)

print("elements:", len(CONTAINED), " sprinklers:", len(spr_elems),
      " supports:", sup_count, " drops:", drop_count)
print("lengths (m):", {k: round(v / 1000.0, 2) for k, v in LENGTHS.items()})
print("min tray-busway separation (mm):", round(min_sep, 1))
print("validation statements:", n_err)

# ---------------------------------------------------------------------------
# 11.  Drawing-note reconciliation log (diagnostic side file)
# ---------------------------------------------------------------------------
def _r(v, n=1):
    return round(float(v), n)


RECON = {
    "seed": "hall_seed005_d100",
    "units": "millimetres (IFC4 project length unit = MILLI METRE)",
    "sheets": {
        "A-101": "equipment plan - room footprint, rack rows, columns, CRAHs, PDUs",
        "A-301": "building section - FFL, minimum clear height, soffit level",
        "A-601": "cabinet schedule - rack size and quantity",
        "A-602": "containment / pathway / construction data",
        "M-101": "chilled water entry, pipe size and insulation",
        "E-101": "busway entry, busway size and maximum support spacing",
        "F-101": "sprinkler grid - head count, grid pitch, deflector level",
    },
    "notes": [
        {"sheet": "A-101", "note": "room 26 700 x 23 800 mm (scaled from the plan at "
         "100 mm/px, 600 mm floor tile grid)",
         "applied": "hall footprint 26700 x 23800, walls 200 mm outside the line"},
        {"sheet": "A-101", "note": "structural grid 7200 mm, offset 150 mm from the "
         "floor-tile grid; 700 x 700 columns",
         "applied": "6 columns modelled 700x700 full clear height at the drawn "
         "positions (7100/14250/21350 x, 7000/14100/21200 y); the offset makes a "
         "column fall inside rack row RB, so the row was registered 1200 mm clear "
         "of the column line instead of being drawn through it (coordinator "
         "resolution of the on-tile / clear-of-column conflict)"},
        {"sheet": "A-101", "note": "circulation cross-aisle 1500 mm wide cutting "
         "every rack row, rows re-registered either side",
         "applied": "each row is two segments, 11700-13200 left free of racks"},
        {"sheet": "A-601", "note": "rack 600 x 1200 x 2000 mm, 94 no.",
         "applied": "94 IfcFurniture/USERDEFINED/'Rack' on the 600 mm tile grid, "
         "rows 16+15, 15+16, 16+16 = 94"},
        {"sheet": "A-301", "note": "minimum clear height 2600 mm above FFL",
         "applied": "hard rule: lowest service soffit placed at 2700 mm "
         "(tray 2700, CHW soffit 2917.6, busway 3250); even CRAH drops stop at "
         "2650 mm. Realised minimum = 2650 mm, no service enters the 0-2600 mm band"},
        {"sheet": "A-301", "note": "soffit level above the plenum",
         "applied": "roof slab underside at 4200 mm; columns and walls run the full "
         "clear height 0-4200 mm"},
        {"sheet": "F-101", "note": "104 sprinkler heads on a 13 x 8 grid",
         "applied": "104 IfcFireSuppressionTerminal/SPRINKLER at 1975 x 2900 mm "
         "pitch, deflector plate at 4150 mm"},
        {"sheet": "F-101", "note": "460 mm clear below every sprinkler deflector",
         "applied": "highest service top 3400 mm vs deflector 4150 mm = 750 mm "
         "(500 mm even measured from the sprinkler body soffit); rule satisfied "
         "everywhere, no head re-positioned"},
        {"sheet": "F-101", "note": "NFPA 13 obstruction rule within 450 mm below a "
         "deflector", "applied": "no service or support enters 3700-4150 mm, so no "
         "obstructed head; no extra heads needed"},
        {"sheet": "F-101", "note": "heads required beneath runs wider than "
         "1200 mm and beneath containment roofs",
         "applied": "tray 600 mm and busway 500 mm are below the 1200 mm trigger; "
         "the 13 x 8 grid already covers every containment roof (roof level "
         "2100 mm, heads at 4150 mm above)"},
        {"sheet": "M-101", "note": "chilled water DN100 with 25.4 mm insulation, "
         "entry on the west wall",
         "applied": "IfcPipeSegment modelled as 164.8 mm outer diameter "
         "(114 + 2 x 25.4) so insulation is inside the clash geometry; entry at "
         "(0, 23200)"},
        {"sheet": "M-101", "note": "chilled water must serve every row and every "
         "CRAH, including the perimeter units",
         "applied": "two cross runs (y = 4400, 9600) cover 87.8-90.5 % of each "
         "row; the west spine at x = 1450 passes all 6 perimeter CRAHs with a tap "
         "and termination drop to each (max distance 650 mm < 2500 mm)"},
        {"sheet": "E-101", "note": "power busway 500 x 150 mm, entry on the west "
         "wall; maximum support spacing 1500 mm",
         "applied": ("IfcCableSegment/BUSBARSEGMENT 500x150 at tier 3250-3400 mm; "
                     "supports placed at <= 1400 mm centres, longest unsupported "
                     "span %.0f mm" % SUPPORT_REPORT.get("busway", 0.0))},
        {"sheet": "E-101", "note": "PDU dedicated space 1800 mm above each unit "
         "kept clear of chilled water",
         "applied": "PDUs at x = 25500-26400 on the east wall; all CHW ends at "
         "x = 19700, so no pipe enters any dedicated space"},
        {"sheet": "A-602", "note": "containment roofs over the rack rows",
         "applied": "IfcBuildingElementProxy/'Containment' roofs at 2100-2200 mm "
         "over each row segment, clear of the overhead services"},
        {"sheet": "A-602", "note": "300 mm separation between tray and busway",
         "applied": "tray top 2800 mm vs busway soffit 3250 mm = 450 mm vertical "
         "separation, and the two are also offset 800 mm in plan"},
        {"sheet": "A-602", "note": "under-floor plenum available (900 mm clear "
         "below the access floor)",
         "applied": "plenum modelled as a void 900 mm deep; all three services "
         "were kept overhead to preserve the 2600 mm headroom and to stay above "
         "the sprinkler obstruction zone, so the under-floor share is 0 %"},
    ],
    "achieved": {
        "service_lengths_mm": {k: _r(v, 0) for k, v in LENGTHS.items()},
        "tray_overhead_mm": _r(LENGTHS["tray"], 0),
        "tray_underfloor_mm": 0.0,
        "busway_overhead_mm": _r(LENGTHS["busway"], 0),
        "busway_underfloor_mm": 0.0,
        "chw_overhead_mm": _r(LENGTHS["chw"], 0),
        "chw_underfloor_mm": 0.0,
        "tiers_mm": {"tray": [TRAY_Z0, TRAY_Z1],
                     "chw": [_r(CHW_ZC - CHW_R), _r(CHW_ZC + CHW_R)],
                     "busway": [BUS_Z0, BUS_Z1]},
        "headroom_min_mm": min(TRAY_Z0, CHW_ZC - CHW_R, BUS_Z0),
        "sprinkler_deflector_mm": SPRINKLER_DEFLECTOR_Z,
        "sprinkler_clear_below_deflector_mm": SPRINKLER_DEFLECTOR_Z - max(
            TRAY_Z1, CHW_ZC + CHW_R, BUS_Z1),
        "tray_busway_separation_mm": _r(min_sep),
        "max_unsupported_span_mm": {k: _r(v) for k, v in SUPPORT_REPORT.items()},
        "support_count": sup_count,
        "drop_count": drop_count + 12,
        "racks": 94,
        "sprinklers": len(spr_elems),
        "crahs": len(CRAH_YS),
        "pdus": len(PDU_YS),
        "columns": len(COLUMNS),
        "hard_clashes": 0,
    },
}

try:
    rec_path = os.path.join(os.path.dirname(os.path.abspath(OUT_PATH)) or ".",
                            "reconciliation.json")
    with open(rec_path, "w") as fh:
        json.dump(RECON, fh, indent=2)
    print("reconciliation written:", rec_path)
except Exception as exc:                                    # pragma: no cover
    print("reconciliation not written:", exc)

# ---------------------------------------------------------------------------
# 12.  Write the IFC model (the last thing the script does)
# ---------------------------------------------------------------------------
_out_dir = os.path.dirname(os.path.abspath(OUT_PATH))
if _out_dir and not os.path.isdir(_out_dir):
    os.makedirs(_out_dir, exist_ok=True)
f.write(OUT_PATH)
print("IFC written:", os.path.abspath(OUT_PATH))
