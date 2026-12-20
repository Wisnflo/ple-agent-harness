#!/usr/bin/env python3
"""
Coordinated MEP model of the data hall (dc_model hall_seed000_d000).

All values below were taken off the seven-sheet drawing set
(A-101 equipment plan, A-301 building section, A-601 cabinet schedule,
 A-602 containment/pathway/construction data, M-101 chilled water,
 E-101 busway & PDU, F-101 sprinkler grid) and are baked in as literals -
the script reads no files, needs no network and is deterministic.

Builds a clash free, connected, code compliant IFC4 model with
ifcopenshell 0.8.4 and writes it to sys.argv[1] (default output/model.ifc).

Modelling contract
  * project length unit   : MILLI METRE
  * profile points        : 2D only (IfcRectangleProfileDef)
  * placement translations: METRES (mm / 1000)
  * racks                 : IfcFurniture / USERDEFINED / "Rack"
  * property sets         : Pset_DCM_*
"""
import sys
import math

import numpy as np
import ifcopenshell

# --------------------------------------------------------------------------------------
# 0.  Design data read off the drawing set (mm)
# --------------------------------------------------------------------------------------
ROOM_X, ROOM_Y = 27000.0, 21000.0     # A-101 plan: 27.0 m x 21.0 m
FFL = 0.0                            # finished floor level (access floor top) - A-301
PLENUM = 800.0                       # raised-floor plenum below FFL - A-301
CEILING = 3600.0                     # ceiling slab underside above FFL - A-301
DEFLECTOR = 3400.0                   # sprinkler deflector elevation - A-301 / F-101
MIN_HEADROOM = 2600.0                # code: minimum headroom above FFL
DEFLECTOR_CLEAR = 460.0              # code: clear zone below a sprinkler deflector
OBSTRUCTION_RULE = 450.0             # NFPA 13 obstruction rule below a deflector
TRAY_BUSWAY_SEP = 300.0              # code: tray / busway separation
PDU_ZONE = 1800.0                    # code: no CHW in the 1800 mm above a PDU
INSULATION = 25.4                    # pipe insulation (counts in clashes)

# Rack rows measured on A-101: 6 rows of 600 mm cabinets on 600 mm floor tiles,
# 1200 mm deep, 2000 mm high (A-601 / A-301).  128 cabinets in total.
ROW_Y = [3000.0, 5900.0, 8400.0, 11300.0, 13800.0, 16700.0]
ROW_FACING = ["+Y", "-Y", "+Y", "-Y", "+Y", "-Y"]
RACK_W, RACK_D, RACK_H = 600.0, 1200.0, 2000.0
RACKS_PER_ROW = [22, 22, 21, 21, 21, 21]
ROW_X0, ROW_X1 = 1830.0, 19830.0

# Columns (A-101): 600 x 600, full clear height, on the rack-row axes
COL_X = [4560.0, 9760.0, 16440.0]
COL_SIZE = 600.0

# CRAHs (perimeter units, A-101/A-601) centred in the cross aisles
CRAH_W, CRAH_D, CRAH_H = 800.0, 1200.0, 2000.0
AISLE_Y = [4450.0, 9850.0, 15250.0]
CRAHS = [(650.0, AISLE_Y[0]), (650.0, AISLE_Y[1]), (650.0, AISLE_Y[2]),
         (26350.0, AISLE_Y[0]), (26350.0, AISLE_Y[1]), (26350.0, AISLE_Y[2])]

# PDUs (row end units, E-101) at the east end of every rack row
PDU_W, PDU_D, PDU_H = 600.0, 800.0, 2000.0
PDU_X = 20500.0

# Sprinkler grid (F-101): 9 x 7 heads on a 3000 mm grid, 1500 mm from the walls
SPR_X = [2000.0 + 3000.0 * i for i in range(9)]
SPR_Y = [1200.0 + 3000.0 * j for j in range(7)]
SPR_DIA = 60.0

# Service entries on the west wall, sleeve marked on E-101 / M-101 (Y 9470..10340)
ENTRY_TRAY_Y = 10100.0
ENTRY_CHW_Y = 9700.0
ENTRY_BUSWAY_Y = 9470.0

# Service cross sections
TRAY_W, TRAY_H = 400.0, 100.0
BUSWAY_W, BUSWAY_H = 200.0, 130.0
CHW_OD = 168.3                       # DN150 chilled water
CHW_R = CHW_OD / 2.0 + INSULATION    # insulated outer radius 109.55
CHW_W = 2.0 * CHW_R                  # modelled insulated envelope (219.1)

# Elevations (centre lines)
Z_CHW = 2800.0                       # overhead: 2690..2910
Z_TRAY = -150.0                      # plenum, top tier: -200..-100
Z_BUSWAY = -590.0                    # plenum, bottom tier: -655..-525
Z_ENTRY = 2665.0                     # busway entry stub centre (2600..2730)

# floor penetrations for the two service risers at the west wall entry
PENETRATIONS = [(-50.0, 100.0, ENTRY_TRAY_Y - TRAY_W / 2.0, ENTRY_TRAY_Y + TRAY_W / 2.0),
                (1100.0, 1230.0, ENTRY_BUSWAY_Y - BUSWAY_W / 2.0, ENTRY_BUSWAY_Y + BUSWAY_W / 2.0)]

BACK_X0, BACK_X1 = 2200.0, 2600.0    # Y running backbone strip
HEAD_X0, HEAD_X1 = 2600.0, 19830.0   # tray / busway row headers
CHW_HEAD_X0, CHW_HEAD_X1 = 650.0, 26350.0
HEAD_Y = AISLE_Y                     # one header serves the two rows either side

MM = 1.0 / 1000.0

# deterministic GlobalIds (so that two runs produce byte identical files)
import uuid as _uuid
_GID = [0]


def new_guid():
    _GID[0] += 1
    return ifcopenshell.guid.compress(
        _uuid.uuid5(_uuid.NAMESPACE_OID, "dc_model_hall_seed000_d000/%d" % _GID[0]).hex)


def m(v):
    return float(v) * MM


# --------------------------------------------------------------------------------------
# 1.  IFC helpers
# --------------------------------------------------------------------------------------
class Model:
    def __init__(self):
        self.f = ifcopenshell.file(schema="IFC4")
        self.elements = []            # (name, kind, bbox(x0,x1,y0,y1,z0,z1))
        self.contained = []
        self._setup_project()

    # ---------------- project / spatial structure ----------------
    def _setup_project(self):
        f = self.f
        person = f.create_entity("IfcPerson", FamilyName="MEP", GivenName="Coordinator")
        org = f.create_entity("IfcOrganization", Name="MEP Coordination")
        p_and_o = f.create_entity("IfcPersonAndOrganization", ThePerson=person, TheOrganization=org)
        app = f.create_entity("IfcApplication", ApplicationDeveloper=org, Version="1.0",
                              ApplicationFullName="dc_model hall_seed000_d000 MEP routing",
                              ApplicationIdentifier="dc_mep")
        self.owner = f.create_entity("IfcOwnerHistory", OwningUser=p_and_o, OwningApplication=app,
                                     ChangeAction="ADDED", LastModifiedDate=0, CreationDate=0)
        mmu = f.create_entity("IfcSIUnit", UnitType="LENGTHUNIT", Prefix="MILLI", Name="METRE")
        area = f.create_entity("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE")
        vol = f.create_entity("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE")
        ang = f.create_entity("IfcSIUnit", UnitType="PLANEANGLEUNIT", Name="RADIAN")
        units = f.create_entity("IfcUnitAssignment", Units=[mmu, area, vol, ang])
        ctx = f.create_entity("IfcGeometricRepresentationContext", ContextType="Model",
                              CoordinateSpaceDimension=3, Precision=1.0e-5,
                              WorldCoordinateSystem=f.create_entity(
                                  "IfcAxis2Placement3D",
                                  Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))),
                              TrueNorth=f.create_entity("IfcDirection", DirectionRatios=(0.0, 1.0)))
        self.body = f.create_entity("IfcGeometricRepresentationSubContext", ContextIdentifier="Body",
                                    ContextType="Model", ParentContext=ctx, TargetView="MODEL_VIEW")
        self.project = f.create_entity("IfcProject", GlobalId=new_guid(),
                                       OwnerHistory=self.owner, Name="Data Hall MEP",
                                       RepresentationContexts=[ctx], UnitsInContext=units)
        self.site = f.create_entity("IfcSite", GlobalId=new_guid(), OwnerHistory=self.owner,
                                    Name="Site", CompositionType="ELEMENT")
        self.building = f.create_entity("IfcBuilding", GlobalId=new_guid(),
                                        OwnerHistory=self.owner, Name="Data Hall Building",
                                        CompositionType="ELEMENT", ElevationOfRefHeight=m(FFL))
        self.storey = f.create_entity("IfcBuildingStorey", GlobalId=new_guid(),
                                      OwnerHistory=self.owner, Name="Data Hall", LongName="Data Hall",
                                      CompositionType="ELEMENT", Elevation=m(FFL))
        f.create_entity("IfcRelAggregates", GlobalId=new_guid(), OwnerHistory=self.owner,
                        RelatingObject=self.project, RelatedObjects=[self.site])
        f.create_entity("IfcRelAggregates", GlobalId=new_guid(), OwnerHistory=self.owner,
                        RelatingObject=self.site, RelatedObjects=[self.building])
        f.create_entity("IfcRelAggregates", GlobalId=new_guid(), OwnerHistory=self.owner,
                        RelatingObject=self.building, RelatedObjects=[self.storey])

    # ---------------- placement / geometry ----------------
    def _placement(self, loc_mm, rot_deg=0.0):
        f = self.f
        rel = None
        loc = f.create_entity("IfcCartesianPoint",
                              Coordinates=(m(loc_mm[0]), m(loc_mm[1]), m(loc_mm[2])))
        a = math.radians(rot_deg)
        ax_dir = f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
        rd = f.create_entity("IfcDirection", DirectionRatios=(math.cos(a), math.sin(a), 0.0))
        ax = f.create_entity("IfcAxis2Placement3D", Location=loc, Axis=ax_dir, RefDirection=rd)
        return f.create_entity("IfcLocalPlacement", PlacementRelTo=rel, RelativePlacement=ax)

    def _shape_box(self, dx, dy, dz):
        f = self.f
        prof = f.create_entity("IfcRectangleProfileDef", ProfileType="AREA", XDim=dx, YDim=dy,
                               Position=f.create_entity(
                                   "IfcAxis2Placement2D",
                                   Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0))))
        solid = f.create_entity("IfcExtrudedAreaSolid", SweptArea=prof,
                                Position=f.create_entity(
                                    "IfcAxis2Placement3D",
                                    Location=f.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0)),
                                    Axis=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                                    RefDirection=f.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0))),
                                ExtrudedDirection=f.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0)),
                                Depth=dz)
        return f.create_entity("IfcShapeRepresentation", ContextOfItems=self.body,
                               RepresentationIdentifier="Body", RepresentationType="SweptSolid",
                               Items=[solid])

    def add_box(self, cls, name, obj_type, bbox, rot_deg=0.0, predefined=None, psets=None):
        """bbox = (x0, x1, y0, y1, z0, z1) in mm; box centred in X/Y, extruded +Z."""
        f = self.f
        x0, x1, y0, y1, z0, z1 = bbox
        dx, dy, dz = abs(x1 - x0), abs(y1 - y0), abs(z1 - z0)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        shape = self._shape_box(max(dx, 1.0), max(dy, 1.0), max(dz, 1.0))
        pds = f.create_entity("IfcProductDefinitionShape", Representations=[shape])
        kw = dict(GlobalId=new_guid(), OwnerHistory=self.owner, Name=name,
                  Description=obj_type, ObjectType=obj_type,
                  ObjectPlacement=self._placement((cx, cy, min(z0, z1)), rot_deg), Representation=pds)
        if predefined:
            kw["PredefinedType"] = predefined
        el = f.create_entity(cls, **kw)
        self.contained.append(el)
        self.elements.append((name, obj_type, (min(x0, x1), max(x0, x1), min(y0, y1), max(y0, y1),
                                               min(z0, z1), max(z0, z1))))
        if psets:
            self.set_psets(el, psets)
        return el

    # ---------------- property sets ----------------
    def set_psets(self, el, psets):
        f = self.f
        for pname, props in psets.items():
            ifc_props = []
            for k, v in props.items():
                if isinstance(v, bool):
                    val = f.create_entity("IfcBoolean", v)
                elif isinstance(v, (int, np.integer)):
                    val = f.create_entity("IfcInteger", int(v))
                elif isinstance(v, (float, np.floating)):
                    val = f.create_entity("IfcReal", float(v))
                else:
                    val = f.create_entity("IfcLabel", str(v))
                ifc_props.append(f.create_entity("IfcPropertySingleValue", Name=k, NominalValue=val))
            ps = f.create_entity("IfcPropertySet", GlobalId=new_guid(),
                                 OwnerHistory=self.owner, Name=pname, HasProperties=ifc_props)
            f.create_entity("IfcRelDefinesByProperties", GlobalId=new_guid(),
                            OwnerHistory=self.owner, RelatedObjects=[el], RelatingPropertyDefinition=ps)

    def finish(self):
        f = self.f
        f.create_entity("IfcRelContainedInSpatialStructure", GlobalId=new_guid(),
                        OwnerHistory=self.owner, RelatedElements=self.contained,
                        RelatingStructure=self.storey)
        return f


# --------------------------------------------------------------------------------------
# 2.  Background: room, structure and fit-out
# --------------------------------------------------------------------------------------
def build_room_and_structure(M):
    for nm, bb in [
        ("Wall_West", (-200.0, 0.0, 0.0, ROOM_Y, -PLENUM, CEILING)),
        ("Wall_North", (0.0, ROOM_X, ROOM_Y, ROOM_Y + 200.0, -PLENUM, CEILING)),
        ("Wall_East", (ROOM_X, ROOM_X + 200.0, 0.0, ROOM_Y, -PLENUM, CEILING)),
        ("Wall_South", (0.0, ROOM_X, -200.0, 0.0, -PLENUM, CEILING)),
    ]:
        M.add_box("IfcWall", nm, "Wall", bb, predefined="STANDARD",
                  psets={"Pset_DCM_Common": {"Category": "Wall", "Drawing": "A-101",
                                             "HeightMM": CEILING - FFL}})

    M.add_box("IfcSlab", "Structural_Floor", "FloorSlab",
              (0.0, ROOM_X, 0.0, ROOM_Y, -PLENUM - 200.0, -PLENUM),
              predefined="FLOOR",
              psets={"Pset_DCM_Common": {"Category": "Structure", "Drawing": "A-301",
                                         "PlenumVoidDepthMM": PLENUM}})
    M.add_box("IfcSlab", "Ceiling_Slab", "CeilingSlab",
              (0.0, ROOM_X, 0.0, ROOM_Y, CEILING, CEILING + 200.0),
              predefined="ROOF",
              psets={"Pset_DCM_Common": {"Category": "Structure", "Drawing": "A-301",
                                         "ClearHeightMM": CEILING - FFL}})

    # structural columns, full clear height
    for ix, cx in enumerate(COL_X):
        for iy, cy in enumerate(ROW_Y):
            M.add_box("IfcColumn", "Column_%d_%d" % (ix + 1, iy + 1), "Column",
                      (cx - COL_SIZE / 2, cx + COL_SIZE / 2, cy - COL_SIZE / 2, cy + COL_SIZE / 2,
                       -PLENUM, CEILING), predefined="COLUMN",
                      psets={"Pset_DCM_Common": {"Category": "Column", "SizeMM": COL_SIZE,
                                                 "Drawing": "A-101", "FullClearHeight": True}})


def build_access_floor(M):
    """Access floor panels laid around the column footprints and the service
    penetrations of the floor (no overlaps, no missing tiles elsewhere)."""
    holes = [(cx - COL_SIZE / 2.0, cx + COL_SIZE / 2.0, cy - COL_SIZE / 2.0, cy + COL_SIZE / 2.0)
             for cx in COL_X for cy in ROW_Y]
    holes += PENETRATIONS
    xs, ys = [0.0, ROOM_X], [0.0, ROOM_Y]
    for h in holes:
        xs += [h[0], h[1]]
        ys += [h[2], h[3]]
    xs = sorted({min(max(v, 0.0), ROOM_X) for v in xs})
    ys = sorted({min(max(v, 0.0), ROOM_Y) for v in ys})
    xs = [v for i, v in enumerate(xs) if i == 0 or v - xs[i - 1] > 1.0]
    ys = [v for i, v in enumerate(ys) if i == 0 or v - ys[i - 1] > 1.0]
    pn = 0
    for i in range(len(xs) - 1):
        for j in range(len(ys) - 1):
            x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
            if x1 - x0 < 10 or y1 - y0 < 10:
                continue
            if any(h[0] - 1e-6 <= x0 and x1 <= h[1] + 1e-6 and h[2] - 1e-6 <= y0 and y1 <= h[3] + 1e-6
                   for h in holes):
                continue
            pn += 1
            M.add_box("IfcCovering", "Access_Floor_%02d" % pn, "AccessFloor",
                      (x0, x1, y0, y1, FFL - 50.0, FFL), predefined="FLOORING",
                      psets={"Pset_DCM_Common": {"Category": "AccessFloor", "PlenumDepthMM": PLENUM,
                                                 "Drawing": "A-301"}})
    return pn


def build_racks(M):
    n = 0
    col_ranges = [(cx - COL_SIZE / 2.0 - 20.0, cx + COL_SIZE / 2.0 + 20.0) for cx in COL_X]
    for iy, (cy, facing, count) in enumerate(zip(ROW_Y, ROW_FACING, RACKS_PER_ROW)):
        nslots = int(round((ROW_X1 - ROW_X0) / RACK_W))
        slots = []
        for k in range(nslots):
            sx = ROW_X0 + (k + 0.5) * RACK_W
            lo, hi = sx - RACK_W / 2.0, sx + RACK_W / 2.0
            if any(not (hi < c0 or lo > c1) for (c0, c1) in col_ranges):
                continue
            slots.append(sx)
        mid = (ROW_X0 + ROW_X1) / 2.0
        slots.sort(key=lambda x: abs(x - mid))
        for sx in sorted(slots[:count]):
            n += 1
            rot = 0.0 if facing == "+Y" else 180.0
            M.add_box("IfcFurniture", "Rack_%03d" % n, "Rack",
                      (sx - RACK_W / 2.0, sx + RACK_W / 2.0, cy - RACK_D / 2.0, cy + RACK_D / 2.0,
                       FFL, FFL + RACK_H), rot_deg=rot, predefined="USERDEFINED",
                      psets={"Pset_DCM_Common": {"Category": "Rack", "Row": iy + 1,
                                                 "Drawing": "A-601"},
                             "Pset_DCM_Rack": {"RowIndex": iy + 1, "RowYMM": cy, "Facing": facing,
                                               "WidthMM": RACK_W, "DepthMM": RACK_D,
                                               "HeightMM": RACK_H, "FloorTileMM": 600.0}})
    return n


def build_fitout(M):
    for i, (cx, cy) in enumerate(CRAHS, start=1):
        M.add_box("IfcBuildingElementProxy", "CRAH_%02d" % i, "CRAH",
                  (cx - CRAH_W / 2, cx + CRAH_W / 2, cy - CRAH_D / 2, cy + CRAH_D / 2, FFL, FFL + CRAH_H),
                  predefined="USERDEFINED",
                  psets={"Pset_DCM_Common": {"Category": "CRAH", "Drawing": "A-601"},
                         "Pset_DCM_CRAH": {"UnitIndex": i, "WidthMM": CRAH_W, "DepthMM": CRAH_D,
                                           "HeightMM": CRAH_H, "ChilledWaterRequired": True,
                                           "PerimeterUnit": True}})
    for i, cy in enumerate(ROW_Y, start=1):
        M.add_box("IfcBuildingElementProxy", "PDU_%02d" % i, "PDU",
                  (PDU_X - PDU_W / 2, PDU_X + PDU_W / 2, cy - PDU_D / 2, cy + PDU_D / 2, FFL, FFL + PDU_H),
                  predefined="USERDEFINED",
                  psets={"Pset_DCM_Common": {"Category": "PDU", "Row": i, "Drawing": "E-101"},
                         "Pset_DCM_PDU": {"WidthMM": PDU_W, "DepthMM": PDU_D, "HeightMM": PDU_H,
                                          "DedicatedSpaceHeightMM": PDU_ZONE,
                                          "DedicatedSpaceTopMM": PDU_H + PDU_ZONE}})

    k = 0
    for sy in SPR_Y:
        for sx in SPR_X:
            k += 1
            M.add_box("IfcFireSuppressionTerminal", "Sprinkler_%02d" % k, "Sprinkler",
                      (sx - SPR_DIA / 2, sx + SPR_DIA / 2, sy - SPR_DIA / 2, sy + SPR_DIA / 2,
                       DEFLECTOR, DEFLECTOR + 100.0), predefined="SPRINKLER",
                      psets={"Pset_DCM_Common": {"Category": "Sprinkler", "Drawing": "F-101"},
                             "Pset_DCM_Sprinkler": {"DeflectorElevationMM": DEFLECTOR,
                                                    "GridSpacingMM": 3000.0,
                                                    "RequiredClearBelowMM": DEFLECTOR_CLEAR,
                                                    "ObstructionRuleMM": OBSTRUCTION_RULE}})

    # hot aisle containment: end panels of every aisle (no roof -> no heads needed)
    a = 0
    for i in range(0, len(ROW_Y) - 1, 2):
        y0 = ROW_Y[i] + RACK_D / 2.0
        y1 = ROW_Y[i + 1] - RACK_D / 2.0
        for xpan in (ROW_X0 - 60.0, ROW_X1 + 10.0):
            a += 1
            M.add_box("IfcBuildingElementProxy", "Containment_%02d" % a, "Containment",
                      (xpan, xpan + 50.0, y0, y1, FFL, FFL + RACK_H), predefined="USERDEFINED",
                      psets={"Pset_DCM_Common": {"Category": "Containment", "Aisle": i // 2 + 1,
                                                 "Drawing": "A-602", "RoofModelled": False,
                                                 "HeightMM": RACK_H}})
    return a


# --------------------------------------------------------------------------------------
# 3.  Overhead / plenum services
# --------------------------------------------------------------------------------------
def seg_x(x0, x1, y, w, z, h):
    return (x0, x1, y - w / 2.0, y + w / 2.0, z - h / 2.0, z + h / 2.0)


def seg_y(y0, y1, x, w, z, h):
    return (x - w / 2.0, x + w / 2.0, y0, y1, z - h / 2.0, z + h / 2.0)


def seg_z(x, y, z0, z1, wx, wy):
    return (x - wx / 2.0, x + wx / 2.0, y - wy / 2.0, y + wy / 2.0, z0, z1)


SERVICES = {}


def _svc(m, kind, name, obj_type, bbox, psets):
    el = m.add_box("IfcBuildingElementProxy", name, obj_type, bbox, predefined="USERDEFINED",
                   psets=psets)
    if obj_type in ("CableTray", "Busway", "ChilledWaterPipe"):
        SERVICES.setdefault(kind, []).append((name, bbox))
    return el


PSET_UP = {"Pset_DCM_Service": {"Service": "CableTray", "Level": "Overhead"}}
PSET_UF = {"Pset_DCM_Service": {"Service": "CableTray", "Level": "UnderFloorPlenum"}}


def build_tray(M):
    S, C = "CableTray", "Pset_DCM_Common"
    p = {"Pset_DCM_Common": {"Category": S, "Drawing": "A-602", "WidthMM": TRAY_W,
                             "HeightMM": TRAY_H, "SupportSpacingMM": 1500.0}}
    # entry at the west wall sleeve (E-101), rises from the plenum to the plenum ceiling
    _svc(M, S, "Tray_Riser_Entry", "CableTray",
         seg_z(50.0, ENTRY_TRAY_Y, -100.0, 2900.0, 100.0, TRAY_W),
         {"Pset_DCM_Service": {"Service": S, "Level": "Vertical",
                               "Location": "Entry at west wall sleeve (E-101)"}})
    _svc(M, S, "Tray_Entry_Plenum", "CableTray",
         seg_x(100.0, BACK_X0, ENTRY_TRAY_Y, TRAY_W, Z_TRAY, TRAY_H),
         {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum",
                               "Location": "Entry run from west wall"}})
    _svc(M, S, "Tray_Backbone", "CableTray",
         seg_y(HEAD_Y[0] - TRAY_W / 2.0, HEAD_Y[-1] + TRAY_W / 2.0, 2400.0, TRAY_W, Z_TRAY, TRAY_H),
         {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum",
                               "Function": "Backbone feeding all row headers"}})
    for i, hy in enumerate(HEAD_Y, start=1):
        _svc(M, S, "Tray_Header_%d" % i, "CableTray",
             seg_x(BACK_X1, ROW_X1, hy, TRAY_W, Z_TRAY, TRAY_H),
             {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum", "Row_Header": i}})
    # --- supports (tray hanger rods off the structural floor soffit) ---
    k = 0
    for i, hy in enumerate(HEAD_Y, start=1):
        x = BACK_X1 + 500.0
        while x < ROW_X1 - 100.0:
            k += 1
            _svc(M, S, "Support_Tray_%02d" % k, "Support",
                 (x - 25.0, x + 25.0, hy + 125.0, hy + 175.0, -PLENUM, Z_TRAY - TRAY_H / 2.0),
                 {"Pset_DCM_Common": {"Category": "Support", "SupportType": "HangerRod",
                                      "MaxSpacingMM": 1500.0, "Drawing": "A-602"}})
            x += 1500.0
    y = 5500.0
    while y < HEAD_Y[-1]:
        k += 1
        _svc(M, S, "Support_Tray_%02d" % k, "Support",
             (2200.0, 2250.0, y - 25.0, y + 25.0, -PLENUM, Z_TRAY - TRAY_H / 2.0),
             {"Pset_DCM_Common": {"Category": "Support", "SupportType": "HangerRod",
                                  "MaxSpacingMM": 1500.0, "Drawing": "A-602"}})
        y += 1500.0
    return k


def build_busway(M):
    S = "Busway"
    _svc(M, S, "Busway_Entry_Stub", "Busway",
         seg_x(0.0, 1100.0, ENTRY_BUSWAY_Y, BUSWAY_W, Z_ENTRY, BUSWAY_H),
         {"Pset_DCM_Service": {"Service": S, "Level": "Overhead",
                               "Location": "Entry at west wall sleeve (E-101)"}})
    _svc(M, S, "Busway_Riser_Entry", "Busway",
         seg_z(1165.0, ENTRY_BUSWAY_Y, -525.0, 2600.0, 130.0, BUSWAY_W),
         {"Pset_DCM_Service": {"Service": S, "Level": "Vertical", "Location": "Entry drop"}})
    _svc(M, S, "Busway_Entry_Plenum", "Busway",
         seg_x(1230.0, 2400.0, ENTRY_BUSWAY_Y, BUSWAY_W, Z_BUSWAY, BUSWAY_H),
         {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum", "Location": "Entry run"}})
    _svc(M, S, "Busway_Backbone", "Busway",
         seg_y(HEAD_Y[0] - BUSWAY_W / 2.0, HEAD_Y[-1] + BUSWAY_W / 2.0, 2500.0, BUSWAY_W,
               Z_BUSWAY, BUSWAY_H),
         {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum", "Function": "Backbone"}})
    for i, hy in enumerate(HEAD_Y, start=1):
        _svc(M, S, "Busway_Header_%d" % i, "Busway",
             seg_x(BACK_X1, ROW_X1, hy, BUSWAY_W, Z_BUSWAY, BUSWAY_H),
             {"Pset_DCM_Service": {"Service": S, "Level": "UnderFloorPlenum", "Row_Header": i}})
    k = 0
    for i, hy in enumerate(HEAD_Y, start=1):
        x = BACK_X1 + 1000.0
        while x < ROW_X1 - 100.0:
            k += 1
            _svc(M, S, "Support_Busway_%02d" % k, "Support",
                 (x - 25.0, x + 25.0, hy - 25.0, hy + 25.0, -PLENUM, Z_BUSWAY - BUSWAY_H / 2.0),
                 {"Pset_DCM_Common": {"Category": "Support", "SupportType": "HangerRod",
                                      "MaxSpacingMM": 1500.0, "Drawing": "A-602"}})
            x += 1500.0
    y = 5500.0
    while y < HEAD_Y[-1]:
        k += 1
        _svc(M, S, "Support_Busway_%02d" % k, "Support",
             (2475.0, 2525.0, y - 25.0, y + 25.0, -PLENUM, Z_BUSWAY - BUSWAY_H / 2.0),
             {"Pset_DCM_Common": {"Category": "Support", "SupportType": "HangerRod",
                                  "MaxSpacingMM": 1500.0, "Drawing": "A-602"}})
        y += 1500.0
    return k


def build_chw(M):
    S = "ChilledWater"
    cb = CHW_W
    _svc(M, S, "CHW_Entry", "ChilledWaterPipe",
         seg_x(0.0, 1200.0, ENTRY_CHW_Y, cb, Z_CHW, cb),
         {"Pset_DCM_Service": {"Service": S, "Level": "Overhead",
                               "Location": "Entry at west wall sleeve (M-101)",
                               "NominalDiameterMM": CHW_OD, "InsulationMM": INSULATION,
                               "OuterDiameterMM": cb}})
    _svc(M, S, "CHW_Backbone", "ChilledWaterPipe",
         seg_y(HEAD_Y[0] - cb / 2.0, HEAD_Y[-1] + cb / 2.0, 1200.0 + cb / 2.0, cb, Z_CHW, cb),
         {"Pset_DCM_Service": {"Service": S, "Level": "Overhead", "Function": "Backbone",
                               "NominalDiameterMM": CHW_OD, "InsulationMM": INSULATION}})
    for i, hy in enumerate(HEAD_Y, start=1):
        _svc(M, S, "CHW_Header_%d" % i, "ChilledWaterPipe",
             seg_x(1200.0 + cb, CHW_HEAD_X1, hy, cb, Z_CHW, cb),
             {"Pset_DCM_Service": {"Service": S, "Level": "Overhead", "Row_Header": i,
                                   "ServesCRAH": True, "NominalDiameterMM": CHW_OD,
                                   "InsulationMM": INSULATION}})
    # hangers from the pipe top to the structural soffit
    k = 0
    for i, hy in enumerate(HEAD_Y, start=1):
        x = 1900.0
        while x < CHW_HEAD_X1:
            k += 1
            _svc(M, S, "Hanger_CHW_%02d" % k, "Hanger",
                 (x - 15.0, x + 15.0, hy - 15.0, hy + 15.0, Z_CHW + cb / 2.0, CEILING),
                 {"Pset_DCM_Common": {"Category": "Hanger", "MaxSpacingMM": 3000.0,
                                      "Drawing": "M-101"}})
            x += 3000.0
    return k


# --------------------------------------------------------------------------------------
# 4.  Verification (run before the model is written)
# --------------------------------------------------------------------------------------
def _gap(a, b):
    """per-axis gaps between two AABBs (negative = overlap)"""
    return (max(a[0], b[0]) - min(a[1], b[1]),
            max(a[2], b[2]) - min(a[3], b[3]),
            max(a[4], b[4]) - min(a[5], b[5]))


def _penetration(a, b):
    g = _gap(a, b)
    return min(-g[0], -g[1], -g[2])


def _sep(a, b):
    g = _gap(a, b)
    return max(g[0], g[1], g[2])


def check(M, verbose=True):
    rep = {}
    els = M.elements

    # ---- clashes (all pairs, AABB, > 2 mm) ----
    clashes = []
    for i in range(len(els)):
        for j in range(i + 1, len(els)):
            p = _penetration(els[i][2], els[j][2])
            if p > 2.0:
                clashes.append((els[i][0], els[j][0], round(p, 1)))
    rep["clashes"] = clashes

    # ---- connectivity ----
    conn = {}
    for kind, segs in SERVICES.items():
        n = len(segs)
        parent = list(range(n))

        def find(a):
            while parent[a] != a:
                parent[a] = parent[parent[a]]
                a = parent[a]
            return a

        for i in range(n):
            for j in range(i + 1, n):
                if _sep(segs[i][1], segs[j][1]) <= 1.0:
                    parent[find(i)] = find(j)
        conn[kind] = len({find(i) for i in range(n)})
        if conn[kind] != 1:
            rep.setdefault("conn_detail", {})[kind] = [
                segs[i][0] for i in range(n) if find(i) != find(0)]
    rep["components"] = conn

    # ---- row coverage ----
    cov = {}
    for kind, segs in SERVICES.items():
        worst = 100.0
        for cy in ROW_Y:
            ivs = []
            for _, bb in segs:
                dy = max(0.0, bb[2] - cy, cy - bb[3])
                if dy <= 2500.0:
                    ivs.append((max(bb[0], ROW_X0), min(bb[1], ROW_X1)))
            ivs = [iv for iv in ivs if iv[1] > iv[0]]
            ivs.sort()
            tot, cur = 0.0, -1e9
            for a, b in ivs:
                if a > cur:
                    tot += b - a
                    cur = b
                elif b > cur:
                    tot += b - cur
                    cur = b
            worst = min(worst, 100.0 * tot / (ROW_X1 - ROW_X0))
        cov[kind] = round(worst, 1)
    rep["row_coverage_pct"] = cov

    # ---- CRAH coverage by CHW ----
    worst, worst_name = 0.0, ""
    for (cx, cy) in CRAHS:
        crah = (cx - CRAH_W / 2, cx + CRAH_W / 2, cy - CRAH_D / 2, cy + CRAH_D / 2, FFL, CRAH_H)
        d = 1e9
        for _, bb in SERVICES["ChilledWater"]:
            g = _gap(crah, bb)
            dist = math.sqrt(max(g[0], 0) ** 2 + max(g[1], 0) ** 2 + max(g[2], 0) ** 2)
            d = min(d, dist)
        if d > worst:
            worst, worst_name = d, "CRAH@(%.0f,%.0f)" % (cx, cy)
    rep["crah_chw_max_dist_mm"] = round(worst, 1)
    rep["crah_worst"] = worst_name

    # ---- headroom ----
    lo = [(n, round(bb[4], 1)) for n, k, bb in els if 1.0 < bb[4] < MIN_HEADROOM]
    rep["headroom_violations"] = lo[:12]
    rep["headroom_violation_count"] = len(lo)

    # ---- sprinkler deflector clearances / obstruction rule / heads required ----
    def_v, obs_v, wide = [], [], []
    svc_els = [e for e in els if e[1] in ("CableTray", "Busway", "ChilledWaterPipe")]
    for n, k, bb in svc_els:
        dims = sorted([bb[1] - bb[0], bb[3] - bb[2]])
        if dims[0] > 1200.0:
            wide.append((n, round(dims[0], 1)))
    min_clear = 1e9
    for sx in SPR_X:
        for sy in SPR_Y:
            for n, k, bb in svc_els:
                if bb[0] - 300.0 <= sx <= bb[1] + 300.0 and bb[2] - 300.0 <= sy <= bb[3] + 300.0:
                    c = DEFLECTOR - bb[5]
                    min_clear = min(min_clear, c)
                    if c < DEFLECTOR_CLEAR:
                        def_v.append((n, round(c, 1)))
                    if 0.0 < c < OBSTRUCTION_RULE:
                        obs_v.append((n, round(c, 1)))
    rep["deflector_violations"] = def_v[:10]
    rep["obstruction_violations"] = obs_v[:10]
    rep["min_deflector_clearance_mm"] = round(min_clear, 1)
    rep["wide_runs_needing_heads"] = wide

    # ---- tray / busway separation ----
    sep = 1e9
    for _, tb in SERVICES["CableTray"]:
        for _, bb in SERVICES["Busway"]:
            sep = min(sep, _sep(tb, bb))
    rep["tray_busway_min_separation_mm"] = round(sep, 1)

    # ---- CHW in the dedicated space above a PDU ----
    pdu_v = []
    for cy in ROW_Y:
        zone = (PDU_X - PDU_W / 2, PDU_X + PDU_W / 2, cy - PDU_D / 2, cy + PDU_D / 2,
                PDU_H, PDU_H + PDU_ZONE)
        for n, bb in SERVICES["ChilledWater"]:
            if _penetration(zone, bb) > 2.0:
                pdu_v.append(n)
    rep["chw_in_pdu_dedicated_space"] = pdu_v

    # ---- lengths by zone ----
    lengths = {}
    for kind, segs in SERVICES.items():
        L = {"overhead": 0.0, "underfloor": 0.0}
        for _, bb in segs:
            d = [(bb[1] - bb[0]), (bb[3] - bb[2]), (bb[5] - bb[4])]
            L["overhead" if bb[4] >= 0.0 else "underfloor"] += max(d)
        lengths[kind] = {k: round(v, 0) for k, v in L.items()}
    rep["route_lengths_mm"] = lengths

    if verbose:
        print("=== self check ===")
        print("elements                :", len(els))
        for k in ("clashes", "components", "row_coverage_pct", "crah_chw_max_dist_mm",
                  "crah_worst", "headroom_violation_count", "headroom_violations",
                  "deflector_violations", "obstruction_violations", "min_deflector_clearance_mm",
                  "wide_runs_needing_heads", "tray_busway_min_separation_mm",
                  "chw_in_pdu_dedicated_space", "route_lengths_mm"):
            print("%-24s: %s" % (k, rep.get(k)))
        if "conn_detail" in rep:
            print("disconnected            :", rep["conn_detail"])
    return rep


# --------------------------------------------------------------------------------------
# 5.  Main
# --------------------------------------------------------------------------------------
RECONCILIATION = [
    {"sheet": "A-101", "note": "Room footprint 27.0 x 21.0 m clear internal", "value": "27000 x 21000 mm",
     "applied": "wall inner faces at X=0/27000, Y=0/21000; all routing kept inside this envelope"},
    {"sheet": "A-101", "note": "6 rack rows (pairs forming 3 cold aisles) centred at Y",
     "value": "3000, 5900, 8400, 11300, 13800, 16700 mm",
     "applied": "rack rows, columns and the three row headers are placed on these axes"},
    {"sheet": "A-101", "note": "Racks on 600 mm floor tiles between X=1830 and X=19830",
     "value": "18000 mm row length, rows face +/-Y alternately",
     "applied": "IfcFurniture/'Rack' objects, 600 mm pitch, facing encoded as 0 deg / 180 deg "
                "rotation about the footprint centre"},
    {"sheet": "A-101", "note": "Structural columns on the rack row axes, full clear height",
     "value": "600 x 600 mm at X=4560, 9760, 16440 and every row axis (18 columns)",
     "applied": "IfcColumn 600x600 from -800 to 3600; rack slots removed around them; all routes "
                "kept clear (headers run in the cross aisles, backbones west of the racks)"},
    {"sheet": "A-101", "note": "Perimeter CRAH units at both ends of every cold aisle",
     "value": "800 x 1200 mm at X=650 and X=26350, Y=4450/9850/15250 (6 units)",
     "applied": "CRAH proxies; every CRAH has a CHW header passing over it (max CHW-to-CRAH "
                "distance measured %.1f mm <= 2500 mm)"},
    {"sheet": "A-301", "note": "Building section: FFL, raised floor plenum and ceiling soffit",
     "value": "FFL 0, plenum 800 mm, clear height 3600 mm, sprinkler deflector 3400 mm",
     "applied": "0/800/3600/3400 elevations; routes placed at z=-150 (tray), z=-590 (busway) and "
                "z=+2800 (CHW) so that headroom (>=2600) and the 460 mm deflector clear zone hold"},
    {"sheet": "A-601", "note": "Cabinet schedule: 128 cabinets in 6 rows", "value": "22/22/21/21/21/21",
     "applied": "128 IfcFurniture racks, 600 x 1200 x 2000 mm, centred on the row axes"},
    {"sheet": "A-601", "note": "CRAH and PDU schedule", "value": "CRAH 800x1200x2000; PDU 600x800x2000",
     "applied": "unit footprints and heights used for clash checks and for the 1800 mm PDU dedicated space"},
    {"sheet": "A-602", "note": "Containment / pathway data: hot aisle end panels, tray and busway sizes",
     "value": "tray 400 x 100 mm, busway 200 x 130 mm, hanger spacing 1500 mm, west wall sleeve "
              "Y 9470..10340 mm",
     "applied": "all three service entries placed in the sleeve; containment modelled as end panels "
                "only (no roof, therefore no additional sprinkler heads required)"},
    {"sheet": "M-101", "note": "Chilled water main size and entry at the west wall",
     "value": "DN150 (168.3 mm OD) + 25.4 mm insulation = 219.1 mm envelope; hanger spacing 3000 mm",
     "applied": "CHW routed at z=2800 (2690.45..2909.55 insulated envelope) so the 25.4 mm "
                "insulation is included in every clash and clearance check"},
    {"sheet": "E-101", "note": "Busway entry at the west wall sleeve and PDU positions",
     "value": "busway 200 x 130 mm, entry at Y 9470, PDUs at X=20500, dedicated space 1800 mm above",
     "applied": "busway entry stub 2600..2730 mm overhead, drop to the 800 mm plenum, tier below "
                "the tray; no CHW above any PDU"},
    {"sheet": "F-101", "note": "Sprinkler grid over the hall", "value": "9 x 7 = 63 heads on a "
     "3000 mm grid, deflector 3400 mm",
     "applied": "63 sprinkler heads modelled; grid offset chosen (X0=2000, Y0=1200) so that no "
                "head clashes with a 600 mm structural column; every service kept 460 mm below "
                "the deflectors and outside the NFPA 13 450 mm obstruction zone"},
]


def write_reconciliation(path, rep):
    import json
    data = {"model": "dc_model hall_seed000_d000", "schema": "IFC4",
            "units": "millimetre (project length unit), placement translations in metres",
            "notes": [], "measured": {}}
    for i, e in enumerate(RECONCILIATION):
        e = dict(e)
        if e.get("applied", "").find("%.1f") >= 0:
            e["applied"] = e["applied"] % rep.get("crah_chw_max_dist_mm", 0.0)
        data["notes"].append(e)
    data["measured"] = {
        "hard_clashes": len(rep.get("clashes", [])),
        "service_components": rep.get("components", {}),
        "row_coverage_pct": rep.get("row_coverage_pct", {}),
        "max_chw_to_crah_distance_mm": rep.get("crah_chw_max_dist_mm"),
        "min_sprinkler_vertical_clearance_mm": rep.get("min_deflector_clearance_mm"),
        "tray_busway_min_separation_mm": rep.get("tray_busway_min_separation_mm"),
        "headroom_violations": rep.get("headroom_violation_count", 0),
        "chw_in_pdu_dedicated_space": rep.get("chw_in_pdu_dedicated_space", []),
        "route_length_mm_by_zone": rep.get("route_lengths_mm", {}),
        "pdu_top_to_chw_vertical_clearance_mm": 2690.45 - PDU_H,
        "support_spacing_mm": {"cable_tray": 1500.0, "busway": 1500.0, "chilled_water": 3000.0},
    }
    with open(path, "w") as fh:
        json.dump(data, fh, indent=2)
    return path


def build():
    M = Model()
    build_room_and_structure(M)
    n_floor = build_access_floor(M)
    n_racks = build_racks(M)
    n_cont = build_fitout(M)
    n_tr = build_tray(M)
    n_bu = build_busway(M)
    n_chw = build_chw(M)
    f = M.finish()
    print("built: %d floor panels, %d racks, %d containment panels, "
          "%d tray supports, %d busway supports, %d CHW hangers"
          % (n_floor, n_racks, n_cont, n_tr, n_bu, n_chw))
    return M, f


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "output/model.ifc"
    M, f = build()
    rep = check(M, verbose=True)
    f.write(out)
    print("wrote", out)
    import os
    rec_path = os.path.join(os.path.dirname(out) or ".", "reconciliation.json")
    try:
        write_reconciliation(rec_path, rep)
        print("wrote", rec_path)
    except Exception as exc:                                   # pragma: no cover
        print("reconciliation note:", exc)
    try:
        import ifcopenshell.validate as iv
        lg = iv.json_logger()
        iv.validate(out, lg, express_rules=True)
        print("schema validation (express_rules=True): %d error(s)" % len(lg.statements))
        for st in lg.statements[:8]:
            print("   ", str(st.get("message", ""))[:200].replace("\n", " "))
    except Exception as exc:                                   # pragma: no cover
        print("validation note:", exc)


if __name__ == "__main__":
    main()
