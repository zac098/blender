"""
Gerador procedural de um pequeno mapa de game: cidade medieval em clima frio.

Uso (sem interface):
  blender -b -P gerar_mapa.py -- --out <pasta> [--mode preview|final] [--shots hero,map] [--save]

Tudo e gerado por codigo (sem texturas externas), de forma deterministica (seed fixa).
Unidades: metros. Cidade centrada em (0,0); castelo ao norte; rio congelado a leste.
"""
import bpy, bmesh, math, random, sys, json, os
from mathutils import Vector, Matrix, noise

# ----------------------------------------------------------------------------
# Argumentos
# ----------------------------------------------------------------------------
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default=None):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if i + 1 < len(argv) else True
    return default
OUT = arg("--out", "/tmp")
MODE = arg("--mode", "preview")
SHOTS = arg("--shots", "hero,map").split(",")
SAVE = "--save" in argv
os.makedirs(OUT, exist_ok=True)

SEED = 1337
rng = random.Random(SEED)

# ----------------------------------------------------------------------------
# Cena limpa
# ----------------------------------------------------------------------------
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def collection(name):
    c = bpy.data.collections.new(name)
    scene.collection.children.link(c)
    return c

# ----------------------------------------------------------------------------
# Relevo
# ----------------------------------------------------------------------------
CITY_R = 58.0
CASTLE_C = (0.0, 30.0)

def smoothstep(e0, e1, x):
    t = max(0.0, min(1.0, (x - e0) / (e1 - e0)))
    return t * t * (3 - 2 * t)

def fbm(x, y, octaves=5, scale=0.012, off=0.0):
    v = 0.0; amp = 1.0; f = scale; tot = 0.0
    for i in range(octaves):
        v += amp * noise.noise(Vector((x * f, y * f, 10.3 + i * 7.1 + off)))
        tot += amp; amp *= 0.5; f *= 2.0
    return v / tot

def river_x(y):
    return 84.0 + 7.0 * math.sin(y / 26.0) + 3.0 * math.sin(y / 9.0 + 1.0)

def height(x, y):
    r = math.hypot(x, y)
    town = 1.0 + 0.025 * y
    dc = math.hypot(x - CASTLE_C[0], y - CASTLE_C[1])
    town += 6.0 * (1.0 - smoothstep(17.0, 28.0, dc))
    hills = 1.5 + 5.0 * (fbm(x, y) * 0.5 + 0.5)
    dx = abs(x - river_x(y))
    mountains = 48.0 * smoothstep(105.0, 200.0, r) * (0.55 + 0.9 * (fbm(x, y, 4, 0.02, 50.0) * 0.5 + 0.5))
    mountains *= smoothstep(12.0, 45.0, dx)
    t = smoothstep(CITY_R + 4.0, CITY_R + 30.0, r)
    h = town * (1.0 - t) + (hills + mountains) * t
    carve = 1.0 - smoothstep(4.5, 9.5, dx)
    return h * (1.0 - carve) + (-2.5) * carve

ICE_Z = -1.25

# ----------------------------------------------------------------------------
# Estradas (polilinhas). paint=False -> nao pinta o terreno (ex.: sobre o rio)
# ----------------------------------------------------------------------------
def ring_pt(ang_deg, rad):
    a = math.radians(ang_deg)
    return (rad * math.cos(a), rad * math.sin(a))

def wiggle(pts, amp=2.0, step=7.0, seed=0.0):
    """Subdivide a polilinha e desloca os pontos internos com ruido -> ruas organicas."""
    out = [pts[0]]
    for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
        L = math.hypot(bx - ax, by - ay)
        n = max(1, int(L / step))
        nx, ny = -(by - ay) / L, (bx - ax) / L
        for k in range(1, n + 1):
            x, y = ax + (bx - ax) * k / n, ay + (by - ay) * k / n
            if k < n:
                o = amp * noise.noise(Vector((x * 0.06, y * 0.06, seed)))
                x, y = x + nx * o, y + ny * o
            out.append((x, y))
    return out

RING_R = 51.5
ring = [ring_pt(a, RING_R + 1.0 * noise.noise(Vector((a * 0.05, 3.3, 0.0)))) for a in range(0, 360, 10)]
ring.append(ring[0])
city_roads = [
    (wiggle([(0, -CITY_R), (1, -40), (0, -21)], 1.5, seed=1.0), 2.4),            # rua principal sul
    (wiggle([(0, -5), (0, 8), (0, 18)], 0.6, seed=2.0), 2.2),                    # subida ao castelo
    (wiggle([(CITY_R, 0), (40, -3), (24, -4), (10, -9)], 2.0, seed=3.0), 2.2),   # rua leste
    (wiggle([(-CITY_R, 0), (-40, 2), (-24, -4), (-10, -10)], 2.0, seed=4.0), 2.2),  # rua oeste
    (ring, 1.3),                                                                  # rua junto a muralha
    (wiggle([(-10, -20), (-22, -34), ring_pt(-128, RING_R)], 2.5, seed=5.0), 1.4),
    (wiggle([(10, -20), (24, -31), ring_pt(-52, RING_R)], 2.5, seed=6.0), 1.4),
    (wiggle([(10, -6), (25, 9), ring_pt(26, RING_R)], 2.5, seed=7.0), 1.4),
    (wiggle([(-10, -6), (-25, 10), ring_pt(154, RING_R)], 2.5, seed=8.0), 1.4),
    (wiggle([(-24, -4), (-34, 22), ring_pt(128, RING_R)], 2.0, seed=9.0), 1.2),  # becos
    (wiggle([(24, -4), (36, -24), ring_pt(-35, RING_R)], 2.0, seed=10.0), 1.2),
]
BRIDGE_X0, BRIDGE_X1 = river_x(0) - 11.5, river_x(0) + 11.5
out_roads = [
    ([(0, -CITY_R), (0, -85), (-12, -140), (-30, -250)], 2.6),
    ([(-CITY_R, 0), (-95, -6), (-160, -15), (-250, -30)], 2.4),
    ([(CITY_R, 0), (BRIDGE_X0, 0)], 2.6),
    ([(BRIDGE_X1, 0), (140, 6), (250, 18)], 2.4),
]
def segments_of(roads):
    segs = []
    for pts, hw in roads:
        for a, b in zip(pts[:-1], pts[1:]):
            segs.append((a, b, hw))
    return segs
CITY_SEGS = segments_of(city_roads)
OUT_SEGS = segments_of(out_roads)
ALL_SEGS = CITY_SEGS + OUT_SEGS
SQUARE = (-10.0, 10.0, -20.0, -6.0)  # xmin xmax ymin ymax
FIELDS = [(-40, -95, 0.15, 34, 22), (30, -80, -0.1, 28, 20), (-95, 25, 0.3, 30, 24), (-80, -45, -0.2, 26, 18)]

def seg_dist(px, py, a, b):
    ax, ay = a; bx, by = b
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    qx, qy = ax + t * dx, ay + t * dy
    return math.hypot(px - qx, py - qy), t

# ----------------------------------------------------------------------------
# Materiais
# ----------------------------------------------------------------------------
def new_mat(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    return m, nt, out

def principled(nt, color=(0.8, 0.8, 0.8), rough=0.5, **kw):
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = rough
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return b

def math_node(nt, op, a=None, b=None, clamp=False):
    n = nt.nodes.new("ShaderNodeMath"); n.operation = op; n.use_clamp = clamp
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): n.inputs[i].default_value = v
        else: nt.links.new(v, n.inputs[i])
    return n.outputs[0]

def ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB")
    nt.links.new(fac, r.inputs["Fac"])
    els = r.color_ramp.elements
    c4 = lambda col: (*col, 1.0) if len(col) == 3 else col
    els[0].position, els[0].color = stops[0][0], c4(stops[0][1])
    els[1].position, els[1].color = stops[-1][0], c4(stops[-1][1])
    for pos, col in stops[1:-1]:
        e = els.new(pos); e.color = c4(col)
    return r

def obj_coords(nt):
    tc = nt.nodes.new("ShaderNodeTexCoord")
    return tc.outputs["Object"]

def noise_tex(nt, vec, scale, detail=4.0, w_socket=None):
    n = nt.nodes.new("ShaderNodeTexNoise")
    n.inputs["Scale"].default_value = scale
    n.inputs["Detail"].default_value = detail
    if w_socket is not None:
        n.noise_dimensions = "4D"
        nt.links.new(w_socket, n.inputs["W"])
    nt.links.new(vec, n.inputs["Vector"])
    return n

def normal_z(nt):
    g = nt.nodes.new("ShaderNodeNewGeometry")
    s = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(g.outputs["Normal"], s.inputs[0])
    return s.outputs["Z"]

def bump(nt, height_socket, strength, dist=0.1):
    b = nt.nodes.new("ShaderNodeBump")
    b.inputs["Strength"].default_value = strength
    b.inputs["Distance"].default_value = dist
    nt.links.new(height_socket, b.inputs["Height"])
    return b.outputs["Normal"]

SNOW_COL = (0.80, 0.84, 0.90)
def snow_bsdf(nt, vec):
    s = principled(nt, SNOW_COL, 0.55)
    n = noise_tex(nt, vec, 2.5, 6.0)
    nt.links.new(bump(nt, n.outputs["Fac"], 0.12), s.inputs["Normal"])
    return s

def mix_shader(nt, fac, a, b):
    m = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(fac, m.inputs[0])
    nt.links.new(a, m.inputs[1]); nt.links.new(b, m.inputs[2])
    return m.outputs[0]

def add_snow(nt, base_out, thr, soft=0.08, noise_amt=0.4, noise_scale=0.6, per_object=False):
    vec = obj_coords(nt)
    w = None
    if per_object:
        oi = nt.nodes.new("ShaderNodeObjectInfo")
        w = math_node(nt, "MULTIPLY", oi.outputs["Random"], 60.0)
    n = noise_tex(nt, vec, noise_scale, 3.0, w)
    v = math_node(nt, "ADD", normal_z(nt), math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", n.outputs["Fac"], 0.5), noise_amt))
    r = ramp(nt, v, [(thr, (0, 0, 0)), (thr + soft, (1, 1, 1))])
    return mix_shader(nt, r.outputs["Color"], base_out, snow_bsdf(nt, vec).outputs[0])

def var_attr(nt):
    a = nt.nodes.new("ShaderNodeAttribute"); a.attribute_name = "var"
    return a.outputs["Fac"]

MATS = {}
def build_materials():
    # --- Terreno: neve + lama nas estradas + calcamento na praca + rocha nas encostas
    m, nt, out = new_mat("Terreno"); MATS["Terreno"] = m
    vec = obj_coords(nt)
    attr = nt.nodes.new("ShaderNodeAttribute"); attr.attribute_name = "estrada"
    sep = nt.nodes.new("ShaderNodeSeparateColor"); nt.links.new(attr.outputs["Color"], sep.inputs[0])
    patch = noise_tex(nt, vec, 0.12, 6.0)
    snow = principled(nt, SNOW_COL, 0.55)
    tint = ramp(nt, noise_tex(nt, vec, 0.02, 3.0).outputs["Fac"], [(0.35, (0.76, 0.81, 0.89)), (0.65, (0.86, 0.88, 0.92))])
    nt.links.new(tint.outputs["Color"], snow.inputs["Base Color"])
    fine = noise_tex(nt, vec, 1.5, 8.0)
    nt.links.new(bump(nt, fine.outputs["Fac"], 0.15, 0.3), snow.inputs["Normal"])
    rock = principled(nt, (0.2, 0.19, 0.18), 0.85)
    rc = ramp(nt, noise_tex(nt, vec, 0.4, 6.0).outputs["Fac"], [(0.3, (0.12, 0.115, 0.11)), (0.7, (0.27, 0.26, 0.24))])
    nt.links.new(rc.outputs["Color"], rock.inputs["Base Color"])
    slope = math_node(nt, "ADD", normal_z(nt), math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", patch.outputs["Fac"], 0.5), 0.35))
    slope_m = ramp(nt, slope, [(0.70, (1, 1, 1)), (0.80, (0, 0, 0))])
    sh = mix_shader(nt, slope_m.outputs["Color"], snow.outputs[0], rock.outputs[0])
    mud = principled(nt, (0.1, 0.085, 0.07), 0.38)
    mc = ramp(nt, noise_tex(nt, vec, 0.8, 5.0).outputs["Fac"], [(0.3, (0.11, 0.095, 0.08)), (0.7, (0.3, 0.28, 0.26))])
    nt.links.new(mc.outputs["Color"], mud.inputs["Base Color"])
    rv = math_node(nt, "ADD", math_node(nt, "MULTIPLY", sep.outputs[0], 1.3), math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", patch.outputs["Fac"], 0.5), 1.1))
    road_m = ramp(nt, rv, [(0.6, (0, 0, 0)), (0.8, (0.85, 0.85, 0.85))])
    sh = mix_shader(nt, road_m.outputs["Color"], sh, mud.outputs[0])
    cob = principled(nt, (0.24, 0.23, 0.22), 0.7)
    vor = nt.nodes.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 1.6
    nt.links.new(vec, vor.inputs["Vector"])
    cc = ramp(nt, vor.outputs["Distance"], [(0.0, (0.07, 0.065, 0.06)), (0.15, (0.2, 0.19, 0.18)), (0.6, (0.3, 0.29, 0.27))])
    nt.links.new(cc.outputs["Color"], cob.inputs["Base Color"])
    nt.links.new(bump(nt, vor.outputs["Distance"], 0.4, 0.05), cob.inputs["Normal"])
    cv = math_node(nt, "SUBTRACT", sep.outputs[1], math_node(nt, "MULTIPLY", patch.outputs["Fac"], 0.6))
    cob_m = ramp(nt, cv, [(0.25, (0, 0, 0)), (0.35, (1, 1, 1))])
    sh = mix_shader(nt, cob_m.outputs["Color"], sh, cob.outputs[0])
    nt.links.new(sh, out.inputs["Surface"])

    # --- Pedra (alvenaria irregular) com neve nas superficies horizontais
    m, nt, out = new_mat("Pedra"); MATS["Pedra"] = m
    vec = obj_coords(nt)
    vor = nt.nodes.new("ShaderNodeTexVoronoi"); vor.inputs["Scale"].default_value = 1.4
    nt.links.new(vec, vor.inputs["Vector"])
    edge = nt.nodes.new("ShaderNodeTexVoronoi"); edge.feature = "DISTANCE_TO_EDGE"; edge.inputs["Scale"].default_value = 1.4
    nt.links.new(vec, edge.inputs["Vector"])
    st = principled(nt, (0.3, 0.29, 0.27), 0.85)
    cr = ramp(nt, vor.outputs["Color"], [(0.0, (0.2, 0.195, 0.19)), (1.0, (0.4, 0.38, 0.35))])
    mortar = ramp(nt, edge.outputs["Distance"], [(0.02, (0, 0, 0)), (0.06, (1, 1, 1))])
    mixc = nt.nodes.new("ShaderNodeMix"); mixc.data_type = "RGBA"
    nt.links.new(mortar.outputs["Color"], mixc.inputs[0])
    mixc.inputs[6].default_value = (0.1, 0.1, 0.1, 1)
    nt.links.new(cr.outputs["Color"], mixc.inputs[7])
    nt.links.new(mixc.outputs[2], st.inputs["Base Color"])
    nt.links.new(bump(nt, mortar.outputs["Color"], 0.5, 0.05), st.inputs["Normal"])
    nt.links.new(add_snow(nt, st.outputs[0], 0.78, 0.06, 0.25, 0.5), out.inputs["Surface"])

    # --- Reboco das casas (cor variada por casa via atributo "var")
    m, nt, out = new_mat("Reboco"); MATS["Reboco"] = m
    b = principled(nt, (0.7, 0.66, 0.6), 0.9)
    r = ramp(nt, var_attr(nt), [(0.0, (0.72, 0.68, 0.6)), (0.2, (0.64, 0.58, 0.49)), (0.4, (0.70, 0.62, 0.45)),
                                (0.6, (0.6, 0.55, 0.5)), (0.8, (0.52, 0.32, 0.26)), (1.0, (0.66, 0.64, 0.62))])
    r.color_ramp.interpolation = "CONSTANT"
    dirt = noise_tex(nt, obj_coords(nt), 0.8, 5.0)
    mc = nt.nodes.new("ShaderNodeMix"); mc.data_type = "RGBA"; mc.blend_type = "MULTIPLY"
    mc.inputs[0].default_value = 0.35
    nt.links.new(r.outputs["Color"], mc.inputs[6]); nt.links.new(dirt.outputs["Color"], mc.inputs[7])
    nt.links.new(mc.outputs[2], b.inputs["Base Color"])
    nt.links.new(bump(nt, dirt.outputs["Fac"], 0.1), b.inputs["Normal"])
    nt.links.new(b.outputs[0], out.inputs["Surface"])

    # --- Madeira escura (enxaimel, portas, cercas)
    m, nt, out = new_mat("Madeira"); MATS["Madeira"] = m
    b = principled(nt, (0.07, 0.045, 0.03), 0.75)
    r = ramp(nt, var_attr(nt), [(0.0, (0.05, 0.032, 0.022)), (1.0, (0.13, 0.085, 0.055))])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(add_snow(nt, b.outputs[0], 0.85, 0.05, 0.2, 1.0), out.inputs["Surface"])

    # --- Telhado: telhas escuras/ardosia cobertas de neve irregular
    m, nt, out = new_mat("Telhado"); MATS["Telhado"] = m
    vec = obj_coords(nt)
    b = principled(nt, (0.1, 0.08, 0.07), 0.7)
    r = ramp(nt, var_attr(nt), [(0.0, (0.07, 0.055, 0.05)), (0.5, (0.14, 0.09, 0.07)), (1.0, (0.08, 0.09, 0.1))])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    wave = nt.nodes.new("ShaderNodeTexWave"); wave.wave_type = "BANDS"; wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 3.0; wave.inputs["Distortion"].default_value = 2.0
    nt.links.new(vec, wave.inputs["Vector"])
    nt.links.new(bump(nt, wave.outputs["Fac"], 0.3), b.inputs["Normal"])
    # cobertura quase total, com falhas pequenas (ruido fino) em vez de manchas grandes
    nt.links.new(add_snow(nt, b.outputs[0], 0.5, 0.06, 0.55, 1.3), out.inputs["Surface"])

    # --- Janelas
    m, nt, out = new_mat("Janela_Acesa"); MATS["Janela_Acesa"] = m
    b = principled(nt, (0.05, 0.03, 0.02), 0.4)
    b.inputs["Emission Color"].default_value = (1.0, 0.52, 0.2, 1)
    nt.links.new(math_node(nt, "ADD", math_node(nt, "MULTIPLY", var_attr(nt), 6.0), 3.0), b.inputs["Emission Strength"])
    nt.links.new(b.outputs[0], out.inputs["Surface"])
    m, nt, out = new_mat("Janela_Escura"); MATS["Janela_Escura"] = m
    nt.links.new(principled(nt, (0.012, 0.014, 0.018), 0.15).outputs[0], out.inputs["Surface"])

    # --- Gelo do rio com rachaduras e neve acumulada
    m, nt, out = new_mat("Gelo"); MATS["Gelo"] = m
    vec = obj_coords(nt)
    ice = principled(nt, (0.5, 0.66, 0.78), 0.06)
    cr = nt.nodes.new("ShaderNodeTexVoronoi"); cr.feature = "DISTANCE_TO_EDGE"; cr.inputs["Scale"].default_value = 0.25
    nt.links.new(vec, cr.inputs["Vector"])
    cm = ramp(nt, cr.outputs["Distance"], [(0.0, (0.85, 0.9, 0.95)), (0.03, (0.42, 0.58, 0.7))])
    nt.links.new(cm.outputs["Color"], ice.inputs["Base Color"])
    rn = ramp(nt, noise_tex(nt, vec, 0.3, 4.0).outputs["Fac"], [(0.3, (0.03, 0.03, 0.03)), (0.7, (0.25, 0.25, 0.25))])
    nt.links.new(rn.outputs["Color"], ice.inputs["Roughness"])
    sn = noise_tex(nt, vec, 0.05, 5.0)
    sm = ramp(nt, sn.outputs["Fac"], [(0.5, (0, 0, 0)), (0.6, (1, 1, 1))])
    nt.links.new(mix_shader(nt, sm.outputs["Color"], ice.outputs[0], snow_bsdf(nt, vec).outputs[0]), out.inputs["Surface"])

    # --- Vegetacao e rochas
    m, nt, out = new_mat("Pinheiro"); MATS["Pinheiro"] = m
    b = principled(nt, (0.025, 0.055, 0.03), 0.8)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    r = ramp(nt, oi.outputs["Random"], [(0.0, (0.018, 0.04, 0.025)), (1.0, (0.04, 0.07, 0.035))])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(add_snow(nt, b.outputs[0], 0.62, 0.12, 0.6, 1.2, per_object=True), out.inputs["Surface"])
    m, nt, out = new_mat("Tronco"); MATS["Tronco"] = m
    nt.links.new(principled(nt, (0.06, 0.045, 0.03), 0.9).outputs[0], out.inputs["Surface"])
    m, nt, out = new_mat("Rocha"); MATS["Rocha"] = m
    b = principled(nt, (0.2, 0.19, 0.18), 0.85)
    r = ramp(nt, noise_tex(nt, obj_coords(nt), 1.5, 6.0).outputs["Fac"], [(0.3, (0.1, 0.1, 0.1)), (0.7, (0.28, 0.27, 0.25))])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])
    nt.links.new(add_snow(nt, b.outputs[0], 0.5, 0.1, 0.5, 0.8, per_object=True), out.inputs["Surface"])

    # --- Tecidos (bancas do mercado, bandeiras) e fogo
    for name, col in (("Tecido_Vermelho", (0.38, 0.03, 0.03)), ("Tecido_Azul", (0.03, 0.07, 0.26)), ("Tecido_Amarelo", (0.5, 0.33, 0.04))):
        m, nt, out = new_mat(name); MATS[name] = m
        b = principled(nt, col, 0.9)
        nt.links.new(add_snow(nt, b.outputs[0], 0.9, 0.05, 0.3, 1.0), out.inputs["Surface"])
    m, nt, out = new_mat("Fogo"); MATS["Fogo"] = m
    b = principled(nt, (0.1, 0.05, 0.02), 0.5)
    b.inputs["Emission Color"].default_value = (1.0, 0.42, 0.08, 1)
    b.inputs["Emission Strength"].default_value = 25.0
    nt.links.new(b.outputs[0], out.inputs["Surface"])

build_materials()

# ----------------------------------------------------------------------------
# Construtor de malhas (agrupa primitivas em um objeto com varios materiais)
# ----------------------------------------------------------------------------
def T(x, y, z): return Matrix.Translation((x, y, z))
def S(x, y, z): return Matrix.Diagonal((x, y, z, 1.0))
def Rz(a): return Matrix.Rotation(a, 4, "Z")
def Rx(a): return Matrix.Rotation(a, 4, "X")

class Builder:
    def __init__(self, name, coll):
        self.name, self.coll = name, coll
        self.bm = bmesh.new()
        try:
            self.col = self.bm.loops.layers.float_color.new("var")
        except AttributeError:
            self.col = self.bm.loops.layers.color.new("var")
        self.mats = []

    def _tag(self, faces, mat, var):
        if mat not in self.mats: self.mats.append(mat)
        mi = self.mats.index(mat)
        c = (var, var, var, 1.0)
        for f in faces:
            f.material_index = mi
            for l in f.loops: l[self.col] = c

    def _faces(self, verts):
        return {f for v in verts for f in v.link_faces}

    def box(self, mat, M, c, size, var=0.5, rot=None):
        L = M @ T(*c)
        if rot is not None: L = L @ rot
        ret = bmesh.ops.create_cube(self.bm, size=1.0, matrix=L @ S(*size))
        self._tag(self._faces(ret["verts"]), mat, var)

    def cyl(self, mat, M, cz, r1, r2, h, seg=16, var=0.5, rot=None, jitter=0.0):
        L = M @ T(0, 0, cz)
        if rot is not None: L = L @ rot
        ret = bmesh.ops.create_cone(self.bm, cap_ends=True, cap_tris=False, segments=seg,
                                    radius1=r1, radius2=r2, depth=h, matrix=L)
        if jitter:
            for v in ret["verts"]:
                v.co.x += rng.uniform(-jitter, jitter); v.co.y += rng.uniform(-jitter, jitter)
                v.co.z += rng.uniform(-jitter, jitter) * 0.5
        self._tag(self._faces(ret["verts"]), mat, var)

    def poly(self, mat, M, pts, var=0.5):
        vs = [self.bm.verts.new(M @ Vector(p)) for p in pts]
        f = self.bm.faces.new(vs)
        self._tag([f], mat, var)

    def quad(self, mat, M, c, u, v, w, h, var=0.5):
        c, u, v = Vector(c), Vector(u) * (w / 2), Vector(v) * (h / 2)
        self.poly(mat, M, [c - u - v, c + u - v, c + u + v, c - u + v], var)

    def finish(self):
        bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        me = bpy.data.meshes.new(self.name)
        self.bm.to_mesh(me); self.bm.free()
        for mname in self.mats: me.materials.append(MATS[mname])
        ob = bpy.data.objects.new(self.name, me)
        self.coll.objects.link(ob)
        return ob

def ground_min(x, y, r):
    return min(height(x + dx, y + dy) for dx, dy in ((0, 0), (r, 0), (-r, 0), (0, r), (0, -r)))

# ----------------------------------------------------------------------------
# Terreno
# ----------------------------------------------------------------------------
def build_terrain():
    coll = collection("Terreno")
    N, SIZE = 400, 500.0
    step = SIZE / N
    verts, faces, cols = [], [], []
    for j in range(N + 1):
        y = -SIZE / 2 + j * step
        for i in range(N + 1):
            x = -SIZE / 2 + i * step
            z = height(x, y)
            verts.append((x, y, z))
            road = 0.0; cob = 0.0
            if abs(x) < 260 and abs(y) < 260:
                for a, b, hw in ALL_SEGS:
                    if min(a[0], b[0]) - hw - 3 > x or max(a[0], b[0]) + hw + 3 < x: continue
                    if min(a[1], b[1]) - hw - 3 > y or max(a[1], b[1]) + hw + 3 < y: continue
                    d, _ = seg_dist(x, y, a, b)
                    road = max(road, 1.0 - smoothstep(hw - 0.5, hw + 0.7, d))
                if SQUARE[0] <= x <= SQUARE[1] and SQUARE[2] <= y <= SQUARE[3]:
                    cob = 1.0; road = max(road, 0.4)
                if math.hypot(x - CASTLE_C[0], y - CASTLE_C[1] - 1) < 12:
                    road = max(road, 0.45)
                if math.hypot(x, y) < CITY_R - 3:
                    road = max(road, 0.15 + 0.2 * (fbm(x, y, 3, 0.15, 9.0) * 0.5 + 0.5))
            cols.extend((road, cob, 0.0, 1.0))
    for j in range(N):
        for i in range(N):
            a = j * (N + 1) + i
            faces.append((a, a + 1, a + N + 2, a + N + 1))
    me = bpy.data.meshes.new("Terreno")
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    attr = me.color_attributes.new(name="estrada", type="FLOAT_COLOR", domain="POINT")
    attr.data.foreach_set("color", cols)
    me.materials.append(MATS["Terreno"])
    ob = bpy.data.objects.new("Terreno", me)
    coll.objects.link(ob)

    # Rio congelado: faixa de gelo seguindo o leito
    B = Builder("Rio_Congelado", collection("Rio"))
    ys = [y for y in range(-250, 251, 4)]
    for y0, y1 in zip(ys[:-1], ys[1:]):
        x0, x1 = river_x(y0), river_x(y1)
        B.poly("Gelo", Matrix.Identity(4), [(x0 - 10, y0, ICE_Z), (x0 + 10, y0, ICE_Z), (x1 + 10, y1, ICE_Z), (x1 - 10, y1, ICE_Z)])
    B.finish()

# ----------------------------------------------------------------------------
# Muralhas, torres e portoes
# ----------------------------------------------------------------------------
def wall_segment(B, p0, p1, thick, hgt, outer=-1, merlons=True):
    (x0, y0), (x1, y1) = p0, p1
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy); ang = math.atan2(dy, dx)
    hs = [height(x0 + dx * t, y0 + dy * t) for t in (0, 0.25, 0.5, 0.75, 1)]
    zb, zt = min(hs) - 3.0, max(hs) + hgt
    M = T((x0 + x1) / 2, (y0 + y1) / 2, 0) @ Rz(ang)
    B.box("Pedra", M, (0, 0, (zb + zt) / 2), (L, thick, zt - zb), rng.random())
    if merlons:
        n = max(1, int(L / 2.0))
        for i in range(n):
            x = -L / 2 + (i + 0.5) * L / n
            B.box("Pedra", M, (x, outer * (thick / 2 - 0.3), zt + 0.6), (1.0, 0.6, 1.2))
        B.box("Pedra", M, (0, -outer * (thick / 2 - 0.2), zt + 0.4), (L, 0.4, 0.8))

def round_tower(B, x, y, r, hgt, roof_mat="Telhado", flag=None):
    zg = ground_min(x, y, r)
    zt = height(x, y) + hgt
    M = T(x, y, 0)
    B.cyl("Pedra", M, (zg - 3 + zt) / 2, r, r, zt - zg + 3, 18, rng.random())
    B.cyl("Pedra", M, zt + 0.3, r + 0.4, r + 0.4, 0.8, 18)
    hr = r * 1.6
    B.cyl(roof_mat, M, zt + 0.7 + hr / 2, r + 0.8, 0.0, hr, 18, rng.random())
    for k in range(4):
        a = k * math.pi / 2 + 0.4
        B.box("Janela_Acesa" if rng.random() < 0.5 else "Janela_Escura", M @ Rz(a), (r + 0.02, 0, zt - 3.5), (0.05, 0.4, 1.1), rng.random())
    if flag:
        add_flag(B, x, y, zt + 0.7 + hr - 0.3, flag)
    return zt

def square_tower(B, x, y, sx, sy, hgt, ang=0.0, pyramid=True, flag=None):
    zg = ground_min(x, y, max(sx, sy) / 2)
    zt = height(x, y) + hgt
    M = T(x, y, 0) @ Rz(ang)
    B.box("Pedra", M, (0, 0, (zg - 3 + zt) / 2), (sx, sy, zt - zg + 3), rng.random())
    for i, (px, py) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        B.box("Pedra", M, (px * (sx / 2 - 0.4), py * (sy / 2 - 0.4), zt + 0.6), (0.8, 0.8, 1.2))
    if pyramid:
        hr = max(sx, sy) * 1.1
        B.cyl("Telhado", M, zt + 0.3 + hr / 2, max(sx, sy) * 0.78, 0.0, hr, 4, rng.random(), rot=Rz(math.pi / 4))
        if flag: add_flag(B, x, y, zt + 0.3 + hr - 0.3, flag)
    return zt

def add_flag(B, x, y, z, mat):
    M = T(x, y, 0)
    B.cyl("Madeira", M, z + 2.0, 0.07, 0.07, 4.0, 6)
    pts = []
    for k in range(7):
        u = k / 6 * 2.6
        pts.append((u, 0.25 * math.sin(u * 2.2)))
    for (u0, v0), (u1, v1) in zip(pts[:-1], pts[1:]):
        B.poly(mat, M @ Rz(0.6), [(u0, v0, z + 3.9), (u1, v1, z + 3.9 - 0.05 * u1), (u1, v1, z + 2.4 - 0.05 * u1), (u0, v0, z + 2.4)])

def gatehouse(B, gx, gy, ang, open_w=6.0, hgt=13.0, flag="Tecido_Vermelho"):
    t = Vector((-math.sin(ang), math.cos(ang)))  # direcao tangente (ao longo da muralha)
    off = open_w / 2 + 3.0
    for s in (-1, 1):
        square_tower(B, gx + t.x * off * s, gy + t.y * off * s, 6.0, 7.0, hgt, ang, True, flag if s == 1 else None)
    z = height(gx, gy)
    M = T(gx, gy, 0) @ Rz(ang)
    B.box("Pedra", M, (0, 0, z + 6.0 + (hgt - 6.0) / 2), (5.0, open_w + 0.2, hgt - 6.0))
    B.box("Madeira", M, (0, 0, z + 5.6), (0.6, open_w + 0.2, 0.8))  # viga do portao
    for s in (-1, 1):
        B.box("Fogo", M, (3.3 * s, open_w / 2 + 0.4, z + 3.0), (0.25, 0.25, 0.35))
        B.box("Fogo", M, (3.3 * s, -(open_w / 2 + 0.4), z + 3.0), (0.25, 0.25, 0.35))

GATES = {270: "Portao Sul", 0: "Portao Leste", 180: "Portao Oeste"}
def build_walls():
    B = Builder("Muralha_Cidade", collection("Muralhas"))
    angs = [k * 22.5 for k in range(16)]
    pts = {}
    for a in angs:
        rr = CITY_R if int(a) in GATES else CITY_R + rng.uniform(-1.5, 1.5)
        pts[a] = ring_pt(a, rr)
    for i, a in enumerate(angs):
        b = angs[(i + 1) % 16]
        p0, p1 = Vector(pts[a]), Vector(pts[b])
        # recua as pontas para encaixar nos portoes
        d = (p1 - p0).normalized()
        if int(a) in GATES: p0 = p0 + d * 6.5
        if int(b) in GATES: p1 = p1 - d * 6.5
        wall_segment(B, tuple(p0), tuple(p1), 2.6, 8.0, outer=-1)
    for a in angs:
        x, y = pts[a]
        if int(a) in GATES:
            gatehouse(B, x, y, math.radians(a), 6.0, 13.0)
        else:
            round_tower(B, x, y, 3.3, 12.0, flag="Tecido_Vermelho" if int(a) % 90 == 45 else None)
    B.finish()

# ----------------------------------------------------------------------------
# Castelo
# ----------------------------------------------------------------------------
def gable_roof(B, M, w, d, zb, pitch_deg, mat="Telhado", var=0.5, over=0.5, gable_mat="Reboco", gvar=0.5, thick=0.25):
    """Telhado de duas aguas; cumeeira ao longo do eixo X local. Retorna z da cumeeira."""
    p = math.radians(pitch_deg)
    hr = (d / 2) * math.tan(p)
    a = w / 2 + 0.35
    ey, ez = d / 2 + over, zb - over * math.tan(p)
    L = math.hypot(ey, (zb + hr) - ez) + 0.15
    for s in (-1, 1):
        cy, cz = s * ey / 2, (ez + zb + hr) / 2 + thick / 2
        B.box(mat, M, (0, cy, cz), (2 * a, L, thick), var, rot=Rx(-s * p))
    for s in (-1, 1):
        x = s * w / 2
        B.poly(gable_mat, M, [(x, -d / 2, zb), (x, d / 2, zb), (x, 0, zb + hr)], gvar)
    return zb + hr

def build_castle():
    B = Builder("Castelo", collection("Castelo"))
    cx, cy, h = CASTLE_C[0], CASTLE_C[1], 14.0
    corners = [(cx - h, cy - h), (cx + h, cy - h), (cx + h, cy + h), (cx - h, cy + h)]
    for i in range(4):
        p0, p1 = Vector(corners[i]), Vector(corners[(i + 1) % 4])
        d = (p1 - p0).normalized()
        p0, p1 = p0 + d * 3.0, p1 - d * 3.0
        if i == 0:  # parede sul: abre o portao
            mid = (p0 + p1) / 2
            wall_segment(B, tuple(p0), tuple(mid - d * 6.5), 2.6, 9.5, -1)
            wall_segment(B, tuple(mid + d * 6.5), tuple(p1), 2.6, 9.5, -1)
        else:
            wall_segment(B, tuple(p0), tuple(p1), 2.6, 9.5, -1)
    for x, y in corners:
        round_tower(B, x, y, 3.6, 15.0, flag="Tecido_Vermelho")
    gatehouse(B, cx, cy - h, math.radians(270), 6.0, 14.0, flag="Tecido_Azul")
    # torre de menagem
    kx, ky = cx + 3.0, cy + 5.0
    zk = square_tower(B, kx, ky, 12.0, 12.0, 22.0, 0.0, pyramid=False)
    M = T(kx, ky, 0)
    for k in range(5):
        for s in (-1, 1):
            B.box("Pedra", M, (-6 + 0.5 + k * 2.75, s * 5.8, zk + 0.6), (1.0, 0.6, 1.2))
            B.box("Pedra", M, (s * 5.8, -6 + 0.5 + k * 2.75, zk + 0.6), (0.6, 1.0, 1.2))
    for px, py in ((1, 1), (-1, 1), (-1, -1), (1, -1)):
        tm = T(kx + px * 6, ky + py * 6, 0)
        B.cyl("Pedra", tm, zk + 2.0, 1.7, 1.7, 8.0, 12)
        B.cyl("Telhado", tm, zk + 6.0 + 2.0, 2.2, 0.0, 4.0, 12, rng.random())
    add_flag(B, kx, ky, zk, "Tecido_Vermelho")
    for k in range(3):
        for s in (-1, 1):
            B.box("Janela_Acesa" if (k + s) % 2 else "Janela_Escura", M, (s * 6.02, -3 + k * 3, height(kx, ky) + 8 + (k % 2) * 6), (0.05, 0.5, 1.4), rng.random())
            B.box("Janela_Acesa" if (k - s) % 2 else "Janela_Escura", M, (-3 + k * 3, s * 6.02, height(kx, ky) + 11), (0.5, 0.05, 1.4), rng.random())
    # salao principal
    hx, hy = cx - 6.0, cy - 5.0
    zh = height(hx, hy)
    M = T(hx, hy, zh)
    B.box("Pedra", M, (0, 0, 2.5), (13.0, 7.0, 9.0))
    gable_roof(B, M, 13.0, 7.0, 7.0, 50, "Telhado", rng.random(), 0.5, "Pedra")
    for k in range(4):
        B.quad("Janela_Acesa", M, (-4.5 + k * 3, -3.53, 4.0), (1, 0, 0), (0, 0, 1), 0.8, 2.0, rng.random())
    B.finish()

# ----------------------------------------------------------------------------
# Igreja
# ----------------------------------------------------------------------------
CHURCH = (-27.0, -17.0)
def build_church():
    B = Builder("Igreja", collection("Igreja"))
    x, y = CHURCH
    z = height(x, y)
    M = T(x, y, z)
    B.box("Pedra", M, (0, 0, 3.5), (22.0, 9.0, 11.0), 0.3)
    gable_roof(B, M, 22.0, 9.0, 9.0, 56, "Telhado", 0.95, 0.6, "Pedra")
    B.cyl("Pedra", T(x + 11.0, y, 0), z + 3.0, 4.2, 4.2, 10.0, 16)
    B.cyl("Telhado", T(x + 11.0, y, 0), z + 8.0 + 2.5, 4.7, 0.0, 5.0, 16, 0.95)
    for k in range(5):
        for s in (-1, 1):
            B.quad("Janela_Acesa", M, (-8 + k * 4, s * 4.53, 5.5), (1, 0, 0), (0, 0, 1), 0.9, 3.2, 0.9)
    # torre do sino e agulha
    tx = x - 14.0
    zt = square_tower(B, tx, y, 7.0, 7.0, 24.0, 0.0, pyramid=False)
    B.cyl("Telhado", T(tx, y, 0), zt + 0.3 + 7.0, 5.3, 0.0, 14.0, 4, 0.95, rot=Rz(math.pi / 4))
    MT = T(tx, y, 0)
    for s in (-1, 1):
        B.quad("Janela_Escura", MT, (s * 3.53, 0, zt - 3.5), (0, 1, 0), (0, 0, 1), 1.2, 2.6)
        B.quad("Janela_Escura", MT, (0, s * 3.53, zt - 3.5), (1, 0, 0), (0, 0, 1), 1.2, 2.6)
    B.quad("Madeira", MT, (-3.53, 0, z + 1.6), (0, 1, 0), (0, 0, 1), 2.0, 3.2)
    B.finish()

# ----------------------------------------------------------------------------
# Casas
# ----------------------------------------------------------------------------
HOUSES = []  # (cx, cy, ang, half_w, half_d)

def rect_corners(cx, cy, ang, hw, hd):
    c, s = math.cos(ang), math.sin(ang)
    return [(cx + c * x - s * y, cy + s * x + c * y) for x, y in ((-hw, -hd), (hw, -hd), (hw, hd), (-hw, hd))]

def obb_overlap(a, b, margin=0.12):
    ra = rect_corners(a[0], a[1], a[2], a[3] + margin, a[4] + margin)
    rb = rect_corners(*b)
    for ang in (a[2], a[2] + math.pi / 2, b[2], b[2] + math.pi / 2):
        ax, ay = math.cos(ang), math.sin(ang)
        pa = [x * ax + y * ay for x, y in ra]; pb = [x * ax + y * ay for x, y in rb]
        if max(pa) < min(pb) or max(pb) < min(pa):
            return False
    return True

def reserved(x, y):
    if abs(x - CASTLE_C[0]) < 19.5 and CASTLE_C[1] - 19.5 < y < CASTLE_C[1] + 20: return True
    if SQUARE[0] - 1.5 < x < SQUARE[1] + 1.5 and SQUARE[2] - 1.5 < y < SQUARE[3] + 1.5: return True
    if -45 < x < -10 and -24 < y < -10: return True
    for a in GATES:
        gx, gy = ring_pt(a, CITY_R)
        if math.hypot(x - gx, y - gy) < 9: return True
    return False

def house_ok(cand, city=True):
    cx, cy, ang, hw, hd = cand
    pts = rect_corners(cx, cy, ang, hw, hd)
    c, s = math.cos(ang), math.sin(ang)
    pts += [(cx, cy)] + [(cx + c * x - s * y, cy + s * x + c * y) for x, y in ((0, -hd), (0, hd), (-hw, 0), (hw, 0))]
    for x, y in pts:
        r = math.hypot(x, y)
        if city:
            if r > CITY_R - 6.0 or reserved(x, y): return False
        else:
            if r < CITY_R + 8 or r > 115 or abs(x - river_x(y)) < 15: return False
            if any(abs(x - fx) < fw / 2 + 2 and abs(y - fy) < fd / 2 + 2 for fx, fy, fa, fw, fd in FIELDS): return False
        for a, b, rhw in ALL_SEGS:
            if seg_dist(x, y, a, b)[0] < rhw + 0.3: return False
    for h in HOUSES:
        if math.hypot(h[0] - cx, h[1] - cy) < 16 and obb_overlap(cand, h): return False
    return True

def build_house(B, P, cand, floors, ridge_x, timber, stone):
    cx, cy, ang, hw, hd = cand
    w, d = hw * 2, hd * 2
    z0 = height(cx, cy)
    M = T(cx, cy, z0) @ Rz(ang)
    var = rng.random()
    wall_mat = "Pedra" if stone else "Reboco"
    wh = 3.0 + 2.7 * (floors - 1)
    B.box("Pedra", M, (0, 0, -0.45), (w + 0.25, d + 0.25, 2.1), rng.random())
    B.box(wall_mat, M, (0, 0, wh / 2), (w, d, wh), var)
    if timber and not stone:
        bv = rng.random()
        for px in (-1, 1):
            for py in (-1, 1):
                B.box("Madeira", M, (px * w / 2, py * d / 2, wh / 2 + 0.3), (0.3, 0.3, wh - 0.6), bv)
        for k in range(floors):
            z = 3.0 + 2.7 * k if k < floors - 1 else wh
            B.box("Madeira", M, (0, -d / 2, z), (w + 0.3, 0.3, 0.25), bv)
            B.box("Madeira", M, (0, d / 2, z), (w + 0.3, 0.3, 0.25), bv)
            B.box("Madeira", M, (-w / 2, 0, z), (0.3, d + 0.3, 0.25), bv)
            B.box("Madeira", M, (w / 2, 0, z), (0.3, d + 0.3, 0.25), bv)
    # telhado
    pitch = rng.uniform(44, 54)
    Mr = M if ridge_x else M @ Rz(math.pi / 2)
    rw, rd = (w, d) if ridge_x else (d, w)
    ztop = gable_roof(B, Mr, rw, rd, wh, pitch, "Telhado", rng.random(), 0.55, wall_mat, var)
    if rng.random() < 0.6:
        chx = rng.uniform(-rw / 3, rw / 3)
        chy = rng.choice((-1, 1)) * rd / 5
        B.box("Pedra", Mr, (chx, chy, (wh + ztop + 1.0) / 2), (0.8, 0.8, ztop + 1.0 - wh))
    # janelas e porta (frente = y local negativo, voltada para a rua)
    door_slot = None
    for fy, length, axis_u, nrm in ((-d / 2, w, (1, 0, 0), (0, -1, 0)), (d / 2, w, (1, 0, 0), (0, 1, 0)),
                                    (-w / 2, d, (0, 1, 0), (-1, 0, 0)), (w / 2, d, (0, 1, 0), (1, 0, 0))):
        n = max(1, int(length / 2.4))
        if door_slot is None:
            door_slot = rng.randrange(n)
        for k in range(floors):
            for i in range(n):
                t = -length / 2 + (i + 0.5) * length / n
                off = 0.06
                if axis_u == (1, 0, 0):
                    c = (t, fy + (off if fy > 0 else -off), 1.6 + 2.7 * k)
                else:
                    c = (fy + (off if fy > 0 else -off), t, 1.6 + 2.7 * k)
                if k == 0 and nrm == (0, -1, 0) and i == door_slot:
                    B.quad("Madeira", M, (c[0], c[1], 1.05), axis_u, (0, 0, 1), 1.1, 2.1, rng.random())
                    continue
                if rng.random() < 0.8:
                    lit = rng.random() < 0.32
                    B.quad("Janela_Acesa" if lit else "Janela_Escura", M, c, axis_u, (0, 0, 1), 0.7, 1.0, rng.random())
    # barris e caixotes na frente de algumas casas
    if rng.random() < 0.35:
        sx = rng.choice((-1, 1)) * (w / 2 - 0.6)
        if rng.random() < 0.5:
            P.cyl("Madeira", M @ T(sx, -d / 2 - 0.6, 0), 0.45, 0.36, 0.36, 0.9, 10, rng.random())
        else:
            P.box("Madeira", M, (sx, -d / 2 - 0.6, 0.35), (0.7, 0.7, 0.7), rng.random(), rot=Rz(rng.uniform(0, 0.6)))

def place_houses():
    coll = collection("Casas")
    B = Builder("Casas", coll)
    P = Builder("Props", coll)
    def try_add(cand, city, floors, ridge_x, timber, stone):
        if house_ok(cand, city):
            HOUSES.append(cand)
            build_house(B, P, cand, floors, ridge_x, timber, stone)
            return True
        return False
    # ao longo das ruas internas
    for a, b, hw in CITY_SEGS:
        ax, ay = a; bx, by = b
        L = math.hypot(bx - ax, by - ay)
        if L < 1: continue
        ang = math.atan2(by - ay, bx - ax)
        nx, ny = -math.sin(ang), math.cos(ang)
        for side in (-1, 1):
            t = rng.uniform(0.5, 2.0)
            while t < L:
                w = rng.uniform(4.5, 7.0); d = rng.uniform(6.5, 10.0)
                tc = t + w / 2
                px, py = ax + (bx - ax) * tc / L, ay + (by - ay) * tc / L
                off = hw + 0.6 + d / 2
                # y local aponta para longe da rua -> a frente (y local negativo) fica voltada para a rua
                cand = (px + nx * side * off, py + ny * side * off, ang + (0 if side == 1 else math.pi), w / 2, d / 2)
                floors = rng.choices((1, 2, 3), (0.15, 0.55, 0.3))[0]
                try_add(cand, True, floors, rng.random() < 0.45, rng.random() < 0.6, rng.random() < 0.15)
                t += w + (rng.uniform(0.15, 0.4) if rng.random() < 0.75 else rng.uniform(1.5, 3.0))
    # segunda passada: casas estreitas preenchendo lacunas nas fachadas das ruas
    for a, b, hw in CITY_SEGS:
        ax, ay = a; bx, by = b
        L = math.hypot(bx - ax, by - ay)
        if L < 1: continue
        ang = math.atan2(by - ay, bx - ax)
        nx, ny = -math.sin(ang), math.cos(ang)
        for side in (-1, 1):
            t = 0.0
            while t < L:
                w = rng.uniform(3.5, 5.0); d = rng.uniform(5.5, 8.0)
                px, py = ax + (bx - ax) * (t + w / 2) / L, ay + (by - ay) * (t + w / 2) / L
                off = hw + 0.6 + d / 2
                cand = (px + nx * side * off, py + ny * side * off, ang + (0 if side == 1 else math.pi), w / 2, d / 2)
                try_add(cand, True, rng.choices((1, 2, 3), (0.2, 0.5, 0.3))[0], rng.random() < 0.6, rng.random() < 0.6, rng.random() < 0.12)
                t += 1.0
    # preenchimento dos quarteiroes
    for _ in range(5000):
        r = 52 * math.sqrt(rng.random()); a = rng.uniform(0, 2 * math.pi)
        x, y = r * math.cos(a), r * math.sin(a)
        best = min(CITY_SEGS, key=lambda s: seg_dist(x, y, s[0], s[1])[0])
        ang = math.atan2(best[1][1] - best[0][1], best[1][0] - best[0][0]) + rng.choice((0, math.pi))
        cand = (x, y, ang, rng.uniform(2.3, 4.0), rng.uniform(3.0, 5.5))
        try_add(cand, True, rng.choices((1, 2, 3), (0.25, 0.55, 0.2))[0], rng.random() < 0.5, rng.random() < 0.6, rng.random() < 0.15)
    city_count = len(HOUSES)
    # fazendas fora das muralhas, ao longo das estradas
    for a, b, hw in OUT_SEGS:
        ax, ay = a; bx, by = b
        L = math.hypot(bx - ax, by - ay)
        ang = math.atan2(by - ay, bx - ax)
        nx, ny = -math.sin(ang), math.cos(ang)
        for side in (-1, 1):
            t = rng.uniform(5, 15)
            while t < L:
                w = rng.uniform(7, 11); d = rng.uniform(6, 8)
                px, py = ax + (bx - ax) * (t + w / 2) / L, ay + (by - ay) * (t + w / 2) / L
                off = hw + rng.uniform(3, 8) + d / 2
                cand = (px + nx * side * off, py + ny * side * off, ang + (0 if side == 1 else math.pi), w / 2, d / 2)
                try_add(cand, False, rng.choice((1, 1, 2)), True, rng.random() < 0.4, rng.random() < 0.2)
                t += w + rng.uniform(8, 25)
    B.finish(); P.finish()
    return city_count, len(HOUSES) - city_count

# ----------------------------------------------------------------------------
# Praca do mercado
# ----------------------------------------------------------------------------
def build_market():
    B = Builder("Mercado", collection("Mercado"))
    cx, cy = 0.0, -13.0
    z = height(cx, cy)
    M = T(cx, cy, z)
    # poco
    B.cyl("Pedra", M, 0.45, 1.4, 1.4, 0.9, 16)
    B.cyl("Janela_Escura", M, 0.91, 1.05, 1.05, 0.02, 16)
    for s in (-1, 1):
        B.box("Madeira", M, (s * 1.25, 0, 1.5), (0.2, 0.2, 2.2))
    gable_roof(B, M, 3.0, 2.4, 2.6, 40, "Telhado", 0.3, 0.2, "Madeira", 0.3, 0.12)
    # bancas
    cloths = ["Tecido_Vermelho", "Tecido_Azul", "Tecido_Amarelo"]
    spots = [(-7, -4.5, 0), (-3, -4.8, 0), (3, -4.8, 0), (7, -4.5, 0), (-7, 4.5, math.pi), (7, 4.5, math.pi), (-8, 0, math.pi / 2), (8, 0, -math.pi / 2)]
    for i, (sx, sy, a) in enumerate(spots):
        Ms = T(cx + sx, cy + sy, height(cx + sx, cy + sy)) @ Rz(a)
        for px in (-1.4, 1.4):
            for py in (-0.9, 0.9):
                B.box("Madeira", Ms, (px, py, 1.1 + (0.25 if py > 0 else 0)), (0.12, 0.12, 2.2 + (0.5 if py > 0 else 0)))
        B.box("Madeira", Ms, (0, -0.3, 0.5), (2.8, 1.0, 1.0), rng.random())
        B.box(cloths[i % 3], Ms, (0, 0, 2.45), (3.2, 2.2, 0.06), rot=Rx(-0.22))
        for k in range(3):
            B.box("Madeira", Ms, (-0.9 + k * 0.9, -0.3, 1.15), (0.5, 0.4, 0.3), rng.random())
    # braseiros
    for sx, sy in ((-9, -6.5), (9, -6.5), (-9, 6.5), (9, 6.5)):
        Mb = T(cx + sx, cy + sy, height(cx + sx, cy + sy))
        B.cyl("Pedra", Mb, 0.4, 0.5, 0.6, 0.8, 10)
        B.cyl("Fogo", Mb, 0.95, 0.42, 0.2, 0.35, 10)
    B.finish()

# ----------------------------------------------------------------------------
# Ponte de pedra
# ----------------------------------------------------------------------------
def build_bridge():
    B = Builder("Ponte", collection("Ponte"))
    x0, x1 = BRIDGE_X0 - 1.0, BRIDGE_X1 + 1.0
    zt = max(height(x0, 0), height(x1, 0)) + 0.25
    M = T((x0 + x1) / 2, 0, 0)
    L = x1 - x0
    B.box("Pedra", M, (0, 0, zt - 0.8), (L, 5.6, 1.6))
    for s in (-1, 1):
        B.box("Pedra", M, (0, s * 2.6, zt + 0.5), (L, 0.45, 1.0))
    for px in (-4.5, 4.5):
        B.box("Pedra", M, (river_x(0) - (x0 + x1) / 2 + px, 0, (zt - 1.6 - 4.0) / 2), (2.4, 6.4, zt - 1.6 + 4.0))
    for s in (-1, 1):
        B.box("Fogo", M, (s * (L / 2 - 0.4), 2.6, zt + 1.2), (0.25, 0.25, 0.3))
        B.box("Fogo", M, (s * (L / 2 - 0.4), -2.6, zt + 1.2), (0.25, 0.25, 0.3))
    B.finish()

# ----------------------------------------------------------------------------
# Cercas das fazendas
# ----------------------------------------------------------------------------
def build_fences():
    B = Builder("Cercas", collection("Fazendas"))
    fields = FIELDS
    for fx, fy, fa, fw, fd in fields:
        pts = rect_corners(fx, fy, fa, fw / 2, fd / 2)
        for i in range(4):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % 4]
            L = math.hypot(x1 - x0, y1 - y0)
            n = int(L / 2.5)
            ang = math.atan2(y1 - y0, x1 - x0)
            for k in range(n + 1):
                x, y = x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n
                if any(seg_dist(x, y, a, b)[0] < hw + 1.0 for a, b, hw in ALL_SEGS):
                    continue
                z = height(x, y)
                B.box("Madeira", T(x, y, z), (0, 0, 0.6), (0.15, 0.15, 1.4), rng.random())
                if k < n:
                    xm, ym = x + (x1 - x0) / n / 2, y + (y1 - y0) / n / 2
                    if any(seg_dist(xm, ym, a, b)[0] < hw + 1.0 for a, b, hw in ALL_SEGS):
                        continue
                    zm = height(xm, ym)
                    for rz in (0.55, 1.05):
                        B.box("Madeira", T(xm, ym, zm) @ Rz(ang), (0, 0, rz), (L / n, 0.08, 0.12), rng.random())
    B.finish()
    return fields

# ----------------------------------------------------------------------------
# Pinheiros e rochas (instancias)
# ----------------------------------------------------------------------------
def pine_mesh(seed):
    r = random.Random(seed)
    B = Builder(f"Pinheiro_{seed}", None)
    M = Matrix.Identity(4)
    B.cyl("Tronco", M, 1.5, 0.28, 0.18, 3.0, 7)
    tiers = r.randint(4, 6)
    for i in range(tiers):
        f = i / tiers
        rad = 2.6 * (1 - f * 0.8) * r.uniform(0.9, 1.1)
        hh = 3.2 * (1 - f * 0.35)
        B.cyl("Pinheiro", M, 1.6 + i * (8.5 / tiers) + hh / 2, rad, 0.05, hh, 9, jitter=0.18, rot=Rz(r.uniform(0, 1)))
    bmesh.ops.recalc_face_normals(B.bm, faces=B.bm.faces[:])
    me = bpy.data.meshes.new(f"Pinheiro_{seed}")
    B.bm.to_mesh(me); B.bm.free()
    for mname in B.mats: me.materials.append(MATS[mname])
    return me

def rock_mesh(seed):
    r = random.Random(seed)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
    o = Vector((r.uniform(0, 100), r.uniform(0, 100), 0))
    for v in bm.verts:
        v.co *= 1.0 + 0.35 * noise.noise(v.co * 1.3 + o)
        v.co.z *= 0.6
    me = bpy.data.meshes.new(f"Rocha_{seed}")
    bm.to_mesh(me); bm.free()
    me.materials.append(MATS["Rocha"])
    return me

def scatter_nature(fields):
    coll = collection("Vegetacao")
    pines = [pine_mesh(s) for s in (11, 22, 33, 44)]
    rocks = [rock_mesh(s) for s in (5, 6, 7)]
    placed = 0
    for _ in range(6000):
        x, y = rng.uniform(-245, 245), rng.uniform(-245, 245)
        r = math.hypot(x, y)
        if r < CITY_R + 9: continue
        if abs(x - river_x(y)) < 13: continue
        z = height(x, y)
        if z > 38: continue
        forest = fbm(x, y, 3, 0.02, 77.0) * 0.5 + 0.5
        if rng.random() > forest * forest * 2.2 * smoothstep(CITY_R + 5, CITY_R + 50, r): continue
        if any(seg_dist(x, y, a, b)[0] < hw + 3.5 for a, b, hw in ALL_SEGS): continue
        if any(math.hypot(x - h[0], y - h[1]) < 9 for h in HOUSES): continue
        if any(abs(x - fx) < fw / 2 + 3 and abs(y - fy) < fd / 2 + 3 for fx, fy, fa, fw, fd in fields): continue
        ob = bpy.data.objects.new("Pinheiro", pines[rng.randrange(len(pines))])
        s = rng.uniform(0.7, 1.45)
        ob.scale = (s, s, s * rng.uniform(0.9, 1.15))
        ob.rotation_euler = (rng.uniform(-0.04, 0.04), rng.uniform(-0.04, 0.04), rng.uniform(0, 6.28))
        ob.location = (x, y, ground_min(x, y, 1.0) - 0.3)
        coll.objects.link(ob)
        placed += 1
        if placed >= 1500: break
    rc = collection("Rochas")
    nr = 0
    for _ in range(600):
        x, y = rng.uniform(-200, 200), rng.uniform(-200, 200)
        if math.hypot(x, y) < CITY_R + 10 or abs(x - river_x(y)) < 9: continue
        if any(seg_dist(x, y, a, b)[0] < hw + 2 for a, b, hw in ALL_SEGS): continue
        ob = bpy.data.objects.new("Rocha", rocks[rng.randrange(3)])
        s = rng.uniform(0.5, 2.2)
        ob.scale = (s * rng.uniform(0.8, 1.4), s, s)
        ob.rotation_euler = (0, 0, rng.uniform(0, 6.28))
        ob.location = (x, y, height(x, y) - 0.2 * s)
        rc.objects.link(ob)
        nr += 1
        if nr >= 120: break
    return placed, nr

# ----------------------------------------------------------------------------
# Iluminacao, mundo, cameras, render
# ----------------------------------------------------------------------------
SUN_EL, SUN_AZ = 14.0, 200.0  # graus; azimute a partir de +X (200 = oeste-sudoeste)
def setup_world():
    w = bpy.data.worlds.new("Ceu_Inverno"); scene.world = w
    w.use_nodes = True
    nt = w.node_tree; nt.nodes.clear()
    sky = nt.nodes.new("ShaderNodeTexSky"); sky.sky_type = "NISHITA"
    sky.sun_disc = False
    sky.sun_elevation = math.radians(SUN_EL)
    sky.sun_rotation = math.radians(90 - SUN_AZ)
    sky.altitude = 400.0
    sky.air_density = 1.2; sky.dust_density = 4.0; sky.ozone_density = 1.5
    bg = nt.nodes.new("ShaderNodeBackground"); bg.inputs["Strength"].default_value = 0.22
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(sky.outputs[0], bg.inputs[0]); nt.links.new(bg.outputs[0], out.inputs[0])
    w.mist_settings.start = 50.0; w.mist_settings.depth = 380.0; w.mist_settings.falloff = "QUADRATIC"

    sd = bpy.data.lights.new("Sol", "SUN")
    sd.energy = 3.2; sd.color = (1.0, 0.84, 0.68); sd.angle = math.radians(1.5)
    so = bpy.data.objects.new("Sol", sd); scene.collection.objects.link(so)
    el, az = math.radians(SUN_EL), math.radians(SUN_AZ)
    d = Vector((math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)))
    so.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()

def add_camera(name, loc, target=None, lens=30.0, ortho=None):
    cd = bpy.data.cameras.new(name)
    cd.clip_end = 2000.0
    if ortho:
        cd.type = "ORTHO"; cd.ortho_scale = ortho
    else:
        cd.lens = lens
    co = bpy.data.objects.new(name, cd); scene.collection.objects.link(co)
    co.location = loc
    if target is not None:
        co.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return co

MAP_CENTER, MAP_SCALE = (10.0, -5.0), 250.0
def setup_render():
    r = scene.render
    r.engine = "CYCLES"
    c = scene.cycles
    c.device = "CPU"
    c.use_denoising = False
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.max_bounces = 6; c.diffuse_bounces = 3; c.glossy_bounces = 2
    c.transmission_bounces = 2; c.transparent_max_bounces = 4
    c.caustics_reflective = False; c.caustics_refractive = False
    c.sample_clamp_indirect = 4.0
    c.blur_glossy = 1.0
    scene.view_settings.view_transform = "AgX"
    for look in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
        try:
            scene.view_settings.look = look; break
        except TypeError:
            continue
    scene.view_settings.exposure = -0.2
    r.image_settings.file_format = "PNG"
    r.image_settings.color_depth = "16"
    vl = scene.view_layers[0]
    vl.use_pass_mist = True
    scene.use_nodes = True
    tree = scene.node_tree
    tree.nodes.clear()
    rl = tree.nodes.new("CompositorNodeRLayers")
    comp = tree.nodes.new("CompositorNodeComposite")
    mul = tree.nodes.new("CompositorNodeMath"); mul.operation = "MULTIPLY"; mul.name = "FogAmount"
    mul.inputs[1].default_value = 0.55
    mix = tree.nodes.new("CompositorNodeMixRGB")
    mix.inputs[2].default_value = (0.58, 0.66, 0.78, 1.0)
    tree.links.new(rl.outputs["Mist"], mul.inputs[0])
    tree.links.new(mul.outputs[0], mix.inputs[0])
    tree.links.new(rl.outputs["Image"], mix.inputs[1])
    tree.links.new(mix.outputs[0], comp.inputs[0])

# ----------------------------------------------------------------------------
# Execucao
# ----------------------------------------------------------------------------
build_terrain()
build_walls()
build_castle()
build_church()
build_market()
build_bridge()
n_city, n_farm = place_houses()
fields = build_fences()
n_trees, n_rocks = scatter_nature(fields)
setup_world()
setup_render()

cam_hero = add_camera("Cam_Panorama", (-56.0, -146.0, 84.0), (12.0, 4.0, 2.0), lens=30.0)
cam_map = add_camera("Cam_Mapa", (MAP_CENTER[0], MAP_CENTER[1], 300.0), None, ortho=MAP_SCALE)
cam_map.rotation_euler = (0, 0, 0)
cam_street = add_camera("Cam_Rua", (0.6, -47.0, height(0, -47) + 5.5), (0.0, 20.0, height(0, 20) + 9.0), lens=26.0)
scene.camera = cam_hero

stats = {"casas_cidade": n_city, "casas_fazenda": n_farm, "pinheiros": n_trees, "rochas": n_rocks}
print("STATS", json.dumps(stats))

labels = [
    ("Castelo", CASTLE_C[0] + 3, CASTLE_C[1] + 5),
    ("Igreja", CHURCH[0] - 4, CHURCH[1]),
    ("Praca do Mercado", 0, -13),
    ("Portao Sul", 0, -CITY_R),
    ("Portao Leste", CITY_R, 0),
    ("Portao Oeste", -CITY_R, 0),
    ("Ponte", river_x(0), 0),
    ("Rio Congelado", river_x(-70), -70),
    ("Fazendas", -40, -95),
]
with open(os.path.join(OUT, "mapa_dados.json"), "w") as f:
    json.dump({"labels": labels, "map_center": MAP_CENTER, "map_scale": MAP_SCALE, "stats": stats}, f, ensure_ascii=False)

if SAVE:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "cidade_medieval_inverno.blend"), compress=True)
if "--glb" in argv:
    # Geometria para engines (Unity/Unreal/Godot). Os materiais procedurais do Cycles NAO sao
    # convertidos pelo glTF: os slots de material vao com o nome, mas as cores precisam ser refeitas na engine.
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "cidade_medieval_inverno.glb"), export_format="GLB",
                              export_cameras=False, export_lights=False)

PRESETS = {
    "preview": {"hero": (960, 540, 32), "map": (600, 600, 16), "street": (640, 360, 24)},
    "final": {"hero": (1920, 1080, 160), "map": (1800, 1800, 96), "street": (1920, 1080, 160)},
}
cams = {"hero": cam_hero, "map": cam_map, "street": cam_street}
fog = {"hero": 0.55, "map": 0.0, "street": 0.35}
for shot in SHOTS:
    if shot not in cams: continue
    w, h, spp = PRESETS[MODE][shot]
    scene.camera = cams[shot]
    scene.render.resolution_x, scene.render.resolution_y = w, h
    scene.render.resolution_percentage = 100
    scene.cycles.samples = spp
    scene.node_tree.nodes["FogAmount"].inputs[1].default_value = fog[shot]
    scene.render.filepath = os.path.join(OUT, f"render_{shot}_{MODE}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", scene.render.filepath)
