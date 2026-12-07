"""Motor 3D del ascensor (MuJoCo): modelo MJCF, cámaras y paso de física.

Se usa en tres modos con el MISMO modelo físico:
  * sin cabeza (headless, `renderizar=False`): solo física, sin contexto gráfico ni matplotlib → Monte Carlo
    y verificaciones masivas (ver src/visualizacion/headless.py);
  * renders de presentación: imágenes fuera de pantalla (hasta 1920×1080) desde cámaras definidas en el
    modelo (ver render_presentacion.py);
  * tiempo real: visor interactivo acoplado a CODESYS/FluidSIM (planta_3d_tiempo_real.py).

Física (coherente con config/parametros_caso.yaml):
  * cabina: junta prismática; masa = cabina + carga; fricción de guías; freno mecánico como fricción
    seca grande en la junta (sostiene el desbalance máximo con margen);
  * contrapeso y polea acoplados a la cabina por restricciones de igualdad (suspensión 1:1); la polea
    lleva la inercia propia + la del motor reflejada por el reductor (i²);
  * puertas: dos hojas con fricción de rodillos (degradable) y fuerza máxima limitada por la constante de
    par del motor del operador (degradable): con desgaste la hoja se satura y tarda más;
  * las puertas de piso acompañan a las de cabina en la parada donde está la cabina (acoplamiento por leva).
Todos los elementos son visuales salvo los cuerpos con junta: no hay contactos (contype=0).
"""
from __future__ import annotations

import numpy as np

ALTURA_CABINA, ANCHO_X, FONDO_Y = 2.2, 1.1, 1.3
Y_FRENTE = -FONDO_Y / 2                 # cara de puertas de la cabina
CAMARAS = {                             # nombre → descripción (para menús y documentación)
    "general": "Vista general del edificio; sigue a la cabina",
    "seguimiento": "Tres cuartos frontal, viaja con la cabina",
    "puertas": "Primer plano de las puertas de cabina y de piso",
    "interior": "Desde el fondo de la cabina hacia las puertas",
    "maquinas": "Sala de máquinas: motor, reductor, freno, polea y tablero de contactores",
    "contrapeso": "Contrapeso y cables, viaja con el contrapeso",
}
F_FRENO = 3.0e4                         # N, fricción equivalente del freno aplicado


def _fmt(*v):
    return " ".join(f"{x:.4f}" for x in v)


def construir_mjcf(p: dict, max_ancho: int = 1920, max_alto: int = 1440) -> str:
    n = int(p["edificio.n_paradas"])
    h = p["edificio.altura_piso"]
    r = p["traccion.radio_polea"]
    i = p["traccion.relacion_reductor"]
    j_polea = p["traccion.inercia_polea"] + p["traccion.inercia_motor"] * i ** 2
    top = (n - 1) * h
    z_maq = top + ALTURA_CABINA + 1.2
    carrera = p["puertas.ancho_paso"] / 2.0
    m_hoja = p["puertas.masa_hojas"] / 2.0
    alto_pozo = top + ALTURA_CABINA + 0.8
    yl = Y_FRENTE - 0.08                # plano de puertas de piso

    pisos = []
    for k in range(n):
        z = k * h
        pisos.append(f"""
    <geom type="box" pos="{_fmt(0, yl - 1.05, z - 0.06)}" size="1.9 1.0 0.06" material="losa"/>
    <geom type="box" pos="{_fmt(-0.62, yl - 0.03, z + 1.12)}" size="0.12 0.06 1.12" material="marco"/>
    <geom type="box" pos="{_fmt(0.62, yl - 0.03, z + 1.12)}" size="0.12 0.06 1.12" material="marco"/>
    <geom type="box" pos="{_fmt(0, yl - 0.03, z + 2.3)}" size="0.74 0.06 0.08" material="marco"/>
    <geom name="lp_izq{k}" type="box" pos="{_fmt(-carrera / 2, yl, z + 1.06)}" size="{_fmt(carrera / 2, 0.012, 1.04)}" material="inox"/>
    <geom name="lp_der{k}" type="box" pos="{_fmt(carrera / 2, yl, z + 1.06)}" size="{_fmt(carrera / 2, 0.012, 1.04)}" material="inox"/>
    <geom type="box" pos="{_fmt(0.98, yl - 0.08, z + 1.1)}" size="0.06 0.01 0.13" material="marco"/>
    <geom name="boton{k}" type="cylinder" pos="{_fmt(0.98, yl - 0.095, z + 1.1)}" euler="1.5708 0 0" size="0.025 0.006" material="boton_off"/>
    <geom name="indicador{k}" type="box" pos="{_fmt(0, yl - 0.1, z + 2.5)}" size="0.16 0.01 0.06" material="indicador_off"/>""")
    pasajeros = "\n".join(
        f'<geom name="pax{k}" type="capsule" fromto="{_fmt(-0.33 + 0.22 * (k % 4), 0.18 - 0.36 * (k // 4), 0.32, -0.33 + 0.22 * (k % 4), 0.18 - 0.36 * (k // 4), 1.32)}" '
        f'size="0.12" rgba="{0.25 + 0.12 * (k % 3):.2f} {0.42 + 0.06 * (k % 2):.2f} .72 0"/>'
        f'<geom name="cab{k}" type="sphere" pos="{_fmt(-0.33 + 0.22 * (k % 4), 0.18 - 0.36 * (k // 4), 1.58)}" size="0.11" rgba=".93 .78 .64 0"/>'
        for k in range(6))
    col_z = (top + ALTURA_CABINA + 0.8 - 1.4) / 2
    columnas = "\n".join(
        f'<geom type="box" pos="{_fmt(cx, cy, col_z - 0.0)}" size="{_fmt(0.09, 0.09, col_z + 1.4)}" material="columna"/>'
        for cx in (-1.85, 1.85) for cy in (yl - 0.1, yl - 2.0))
    bloques = "\n".join(f'<geom type="box" pos="{_fmt(0, 0, -0.6 + 0.24 * b)}" size="0.33 0.07 0.11" material="fundicion"/>'
                        for b in range(6))
    return f"""
<mujoco model="ascensor_residencial">
  <compiler angle="radian" autolimits="true"/>
  <option timestep="0.002" integrator="implicitfast" gravity="0 0 -9.81"/>
  <visual>
    <global offwidth="{max_ancho}" offheight="{max_alto}" fovy="40"/>
    <quality shadowsize="4096" offsamples="8"/>
    <headlight ambient=".28 .28 .30" diffuse=".35 .35 .35" specular=".05 .05 .05"/>
    <map haze="0.25"/>
    <rgba haze=".88 .91 .96 1"/>
  </visual>
  <default>
    <geom contype="0" conaffinity="0"/>
  </default>
  <asset>
    <texture name="cielo" type="skybox" builtin="gradient" rgb1=".96 .97 .99" rgb2=".70 .77 .87" width="512" height="512"/>
    <texture name="suelo" type="2d" builtin="checker" rgb1=".80 .80 .78" rgb2=".72 .72 .70" width="512" height="512"/>
    <texture name="losa" type="2d" builtin="flat" rgb1=".86 .85 .82" rgb2=".86 .85 .82" mark="random" random="0.08" markrgb=".80 .79 .76" width="256" height="256"/>
    <texture name="concreto" type="2d" builtin="flat" rgb1=".74 .73 .70" rgb2=".74 .73 .70" mark="random" random="0.15" markrgb=".66 .65 .62" width="256" height="256"/>
    <material name="suelo" texture="suelo" texrepeat="8 8" reflectance=".12"/>
    <material name="losa" texture="losa" texrepeat="3 2" rgba="1 1 1 .55"/>
    <material name="losa_maq" texture="losa" texrepeat="3 2"/>
    <material name="columna" rgba=".62 .62 .60 1" specular=".2"/>
    <material name="pared" texture="concreto" texrepeat="2 2" rgba="1 1 1 .28"/>
    <material name="muro_pozo" texture="concreto" texrepeat="1 4" rgba="1 1 1 .22"/>
    <material name="vidrio" rgba=".62 .76 .90 .10" specular=".9" shininess=".9"/>
    <material name="inox" rgba=".78 .80 .83 1" specular=".8" shininess=".85" reflectance=".05"/>
    <material name="acero" rgba=".66 .68 .72 1" specular=".6" shininess=".7"/>
    <material name="marco" rgba=".42 .43 .46 1" specular=".4"/>
    <material name="piso_cabina" rgba=".22 .22 .24 1" specular=".3"/>
    <material name="espejo" rgba=".80 .85 .90 1" specular="1" shininess="1" reflectance=".35"/>
    <material name="guia" rgba=".30 .30 .33 1" specular=".5"/>
    <material name="fundicion" rgba=".26 .27 .29 1" specular=".2"/>
    <material name="cable" rgba=".12 .12 .12 1" specular=".6"/>
    <material name="motor" rgba=".16 .33 .58 1" specular=".5"/>
    <material name="reductor" rgba=".38 .40 .44 1" specular=".4"/>
    <material name="seguridad" rgba=".95 .62 .10 1" specular=".3"/>
    <material name="gabinete" rgba=".85 .86 .88 1" specular=".3"/>
    <material name="boton_off" rgba=".35 .35 .36 1" specular=".8"/>
    <material name="indicador_off" rgba=".12 .12 .14 1"/>
    <material name="lampara" rgba="1 .96 .82 1" emission="1"/>
  </asset>
  <worldbody>
    <light name="sol" pos="{_fmt(6, -9, z_maq + 6)}" dir="-0.4 0.6 -1" diffuse=".75 .74 .70" specular=".2 .2 .2" castshadow="true"/>
    <light name="relleno" pos="{_fmt(-6, -4, top / 2 + 2)}" dir="0.8 0.4 -0.3" diffuse=".28 .30 .34" castshadow="false"/>
    <geom type="plane" pos="0 0 -1.4" size="14 14 0.1" material="suelo"/>
    <!-- pozo: foso, muros laterales y trasero translúcidos, guías y amortiguadores -->
    <geom type="box" pos="{_fmt(0, 0.1, -1.35)}" size="1.0 1.0 0.05" material="losa"/>
    <geom type="box" pos="{_fmt(0, FONDO_Y / 2 + 0.62, alto_pozo / 2 - 1.3)}" size="{_fmt(0.95, 0.03, alto_pozo / 2 + 0.05)}" material="vidrio"/>
    <geom type="box" pos="{_fmt(-0.98, 0.1, alto_pozo / 2 - 1.3)}" size="{_fmt(0.03, 0.85, alto_pozo / 2 + 0.05)}" material="muro_pozo"/>
    <geom type="box" pos="{_fmt(-ANCHO_X / 2 - 0.07, 0, alto_pozo / 2 - 1.3)}" size="{_fmt(0.015, 0.045, alto_pozo / 2)}" material="guia"/>
    <geom type="box" pos="{_fmt(ANCHO_X / 2 + 0.07, 0, alto_pozo / 2 - 1.3)}" size="{_fmt(0.015, 0.045, alto_pozo / 2)}" material="guia"/>
    <geom type="box" pos="{_fmt(-0.42, 0.6 + r, alto_pozo / 2 - 1.3)}" size="{_fmt(0.012, 0.03, alto_pozo / 2)}" material="guia"/>
    <geom type="box" pos="{_fmt(0.42, 0.6 + r, alto_pozo / 2 - 1.3)}" size="{_fmt(0.012, 0.03, alto_pozo / 2)}" material="guia"/>
    <geom type="cylinder" pos="{_fmt(0, 0, -1.05)}" size="0.09 0.25" material="seguridad"/>
    <geom type="cylinder" pos="{_fmt(0, 0.6 + r, -1.05)}" size="0.08 0.25" material="seguridad"/>
    {''.join(pisos)}
    <!-- sala de máquinas -->
    <geom type="box" pos="{_fmt(0, 0.45, z_maq - 0.48)}" size="1.25 1.0 0.06" material="losa_maq"/>
    {columnas}
    <geom type="box" pos="{_fmt(0.62, 0.6, z_maq - 0.24)}" size="0.30 0.22 0.18" material="seguridad"/>
    <geom name="motor" type="cylinder" pos="{_fmt(0.62, 0.6, z_maq + 0.12)}" euler="0 1.5708 0" size="0.17 0.22" material="motor"/>
    <geom type="box" pos="{_fmt(0.30, 0.6, z_maq)}" size="0.13 0.20 0.22" material="reductor"/>
    <geom name="freno" type="cylinder" pos="{_fmt(0.92, 0.6, z_maq + 0.12)}" euler="0 1.5708 0" size="0.12 0.05" material="acero"/>
    <geom type="box" pos="{_fmt(-0.75, 1.15, z_maq + 0.25)}" size="0.32 0.12 0.55" material="gabinete"/>
    <geom name="lamp_k1" type="sphere" pos="{_fmt(-0.92, 1.02, z_maq + 0.55)}" size="0.035" material="boton_off"/>
    <geom name="lamp_k2" type="sphere" pos="{_fmt(-0.75, 1.02, z_maq + 0.55)}" size="0.035" material="boton_off"/>
    <geom name="lamp_cadena" type="sphere" pos="{_fmt(-0.58, 1.02, z_maq + 0.55)}" size="0.035" material="boton_off"/>
    <geom name="lamp_fallo" type="sphere" pos="{_fmt(-0.92, 1.02, z_maq + 0.38)}" size="0.035" material="boton_off"/>
    <light name="luz_maquinas" pos="{_fmt(0, 0.4, z_maq + 1.4)}" dir="0 0 -1" diffuse=".35 .35 .33" castshadow="false" attenuation="1 0.1 0"/>
    <site name="t_cab" pos="{_fmt(0, 0.6 - r, z_maq)}" size="0.02"/>
    <site name="t_cw" pos="{_fmt(0, 0.6 + r, z_maq)}" size="0.02"/>
    <body name="polea" pos="{_fmt(0, 0.6, z_maq)}">
      <joint name="j_polea" type="hinge" axis="1 0 0" damping="0"/>
      <inertial pos="0 0 0" mass="80" diaginertia="{_fmt(j_polea, j_polea / 2, j_polea / 2)}"/>
      <geom type="cylinder" euler="0 1.5708 0" size="{r:.3f} 0.07" material="acero"/>
      <geom type="cylinder" euler="0 1.5708 0" size="{r * 0.35:.3f} 0.075" material="marco"/>
      <geom type="box" size="{_fmt(0.076, r * 0.85, 0.022)}" material="seguridad"/>
    </body>
    <camera name="general" pos="{_fmt(10.5, -15.5, top * 0.55 + 3.0)}" mode="targetbody" target="cabina" fovy="52"/>
    <camera name="maquinas" pos="{_fmt(2.4, -2.2, z_maq + 1.5)}" mode="targetbody" target="polea" fovy="50"/>
    <!-- cabina -->
    <body name="cabina" pos="0 0 0">
      <joint name="j_cabina" type="slide" axis="0 0 1" range="{_fmt(-0.3, top + 0.3)}" frictionloss="{p['cabina.friccion_guias']:.1f}"/>
      <inertial pos="0 0 1.1" mass="{p['cabina.masa_cabina']:.1f}" diaginertia="300 300 200"/>
      <geom name="cab_piso" type="box" pos="0 0 0.05" size="{_fmt(ANCHO_X / 2, FONDO_Y / 2, 0.05)}" material="piso_cabina"/>
      <geom name="cab_techo" type="box" pos="{_fmt(0, 0, ALTURA_CABINA)}" size="{_fmt(ANCHO_X / 2, FONDO_Y / 2, 0.05)}" material="acero"/>
      <geom name="cab_fondo" type="box" pos="{_fmt(0, FONDO_Y / 2 - 0.02, 1.12)}" size="{_fmt(ANCHO_X / 2, 0.02, 1.02)}" material="espejo"/>
      <geom name="cab_izq" type="box" pos="{_fmt(-ANCHO_X / 2 + 0.02, 0, 1.12)}" size="{_fmt(0.02, FONDO_Y / 2, 1.02)}" material="inox"/>
      <geom name="cab_der" type="box" pos="{_fmt(ANCHO_X / 2 - 0.02, 0, 1.12)}" size="{_fmt(0.02, FONDO_Y / 2, 1.02)}" rgba=".78 .80 .83 .30"/>
      <geom type="cylinder" fromto="{_fmt(-ANCHO_X / 2 + 0.12, FONDO_Y / 2 - 0.08, 0.92, ANCHO_X / 2 - 0.12, FONDO_Y / 2 - 0.08, 0.92)}" size="0.018" material="inox"/>
      <geom type="box" pos="{_fmt(-0.30, Y_FRENTE + 0.035, 1.12)}" size="0.12 0.012 1.02" material="inox"/>
      <geom type="box" pos="{_fmt(0.30, Y_FRENTE + 0.035, 1.12)}" size="0.12 0.012 1.02" material="inox"/>
      <geom type="box" pos="{_fmt(0.46, Y_FRENTE + 0.05, 1.2)}" size="0.05 0.008 0.22" material="marco"/>
      <geom name="luz" type="box" pos="{_fmt(0, 0, ALTURA_CABINA - 0.06)}" size="0.32 0.42 0.008" material="lampara"/>
      <geom type="box" pos="{_fmt(0, 0, ALTURA_CABINA + 0.15)}" size="{_fmt(ANCHO_X / 2 + 0.1, 0.06, 0.08)}" material="guia"/>
      <light name="luz_cabina" pos="{_fmt(0, 0, ALTURA_CABINA - 0.15)}" dir="0 0 -1" diffuse=".55 .52 .45" castshadow="false" attenuation="1 0.25 0" cutoff="80"/>
      {pasajeros}
      <site name="s_cab" pos="{_fmt(0, 0.6 - r, ALTURA_CABINA + 0.23)}" size="0.03"/>
      <camera name="seguimiento" pos="{_fmt(3.0, -4.6, 1.7)}" mode="targetbody" target="cabina" fovy="50"/>
      <camera name="puertas" pos="{_fmt(0.9, -3.4, 1.55)}" mode="targetbody" target="cabina" fovy="42"/>
      <camera name="interior" pos="{_fmt(0.42, FONDO_Y / 2 - 0.08, 2.08)}" xyaxes="-0.964 0.268 0 -0.101 -0.363 0.926" fovy="72"/>
      <body name="hoja_izq" pos="{_fmt(-carrera / 2, Y_FRENTE - 0.03, 1.06)}">
        <joint name="j_hoja_izq" type="slide" axis="-1 0 0" range="{_fmt(-0.01, carrera + 0.02)}" frictionloss="7.5"/>
        <inertial pos="0 0 0" mass="{m_hoja:.1f}" diaginertia="5 5 1"/>
        <geom type="box" size="{_fmt(carrera / 2, 0.015, 1.02)}" material="inox"/>
      </body>
      <body name="hoja_der" pos="{_fmt(carrera / 2, Y_FRENTE - 0.03, 1.06)}">
        <joint name="j_hoja_der" type="slide" axis="1 0 0" range="{_fmt(-0.01, carrera + 0.02)}" frictionloss="7.5"/>
        <inertial pos="0 0 0" mass="{m_hoja:.1f}" diaginertia="5 5 1"/>
        <geom type="box" size="{_fmt(carrera / 2, 0.015, 1.02)}" material="inox"/>
      </body>
    </body>
    <!-- contrapeso -->
    <body name="contrapeso" pos="{_fmt(0, 0.6 + r, top + 0.75)}">
      <joint name="j_cw" type="slide" axis="0 0 1"/>
      <inertial pos="0 0 0" mass="{p['cabina.masa_contrapeso']:.1f}" diaginertia="50 50 10"/>
      <geom type="box" pos="0 0 0" size="0.38 0.085 0.04" material="marco" />
      <geom type="box" pos="-0.37 0 -0.05" size="0.025 0.085 0.72" material="marco"/>
      <geom type="box" pos="0.37 0 -0.05" size="0.025 0.085 0.72" material="marco"/>
      <geom type="box" pos="0 0 0.7" size="0.38 0.085 0.04" material="marco"/>
      {bloques}
      <site name="s_cw" pos="0 0 0.75" size="0.03"/>
      <camera name="contrapeso" pos="{_fmt(2.2, 2.8, 0.8)}" mode="targetbody" target="contrapeso" fovy="45"/>
    </body>
  </worldbody>
  <equality>
    <joint joint1="j_cw" joint2="j_cabina" polycoef="0 -1 0 0 0" solref="0.002 1"/>
    <joint joint1="j_polea" joint2="j_cabina" polycoef="0 {-1.0 / r:.4f} 0 0 0" solref="0.002 1"/>
  </equality>
  <tendon>
    <spatial name="cable_cab" width="0.011" material="cable"><site site="s_cab"/><site site="t_cab"/></spatial>
    <spatial name="cable_cw" width="0.011" material="cable"><site site="t_cw"/><site site="s_cw"/></spatial>
  </tendon>
  <actuator>
    <motor name="traccion" joint="j_cabina" ctrlrange="-40000 40000"/>
    <motor name="m_izq" joint="j_hoja_izq" ctrlrange="-400 400"/>
    <motor name="m_der" joint="j_hoja_der" ctrlrange="-400 400"/>
  </actuator>
</mujoco>"""


class Mundo3D:
    """Física MuJoCo del ascensor. `renderizar=False` → modo sin cabeza: no crea contexto gráfico."""

    def __init__(self, p, ancho=560, alto=720, renderizar=True, camara=None):
        import mujoco
        self.mj = mujoco
        self.p = p
        self.m = mujoco.MjModel.from_xml_string(construir_mjcf(p))
        self.d = mujoco.MjData(self.m)
        self.ancho, self.alto, self.renderizar = ancho, alto, renderizar
        self._ren = {}                                  # renderizadores por resolución (perezosos)
        self.camara = camara                            # None → cámara libre que sigue a la cabina
        self.cam = mujoco.MjvCamera()
        self.cam.type = mujoco.mjtCamera.mjCAMERA_FREE
        self.cam.distance, self.cam.azimuth, self.cam.elevation = 8.5, 235.0, -14.0
        J = lambda n: mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_JOINT, n)
        self.G = lambda n: mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_GEOM, n)
        self.qa = {n: self.m.jnt_qposadr[J(n)] for n in ("j_cabina", "j_hoja_izq", "j_hoja_der", "j_cw", "j_polea")}
        self.va = {n: self.m.jnt_dofadr[J(n)] for n in ("j_cabina", "j_hoja_izq", "j_hoja_der")}
        self.dof_hojas = [self.va["j_hoja_izq"], self.va["j_hoja_der"]]
        self.n_pisos = int(p["edificio.n_paradas"])
        self.h = p["edificio.altura_piso"]
        self.carrera = p["puertas.ancho_paso"] / 2.0
        self.g_pax = [(self.G(f"pax{k}"), self.G(f"cab{k}")) for k in range(6)]
        self.g_boton = [self.G(f"boton{k}") for k in range(self.n_pisos)]
        self.g_ind = [self.G(f"indicador{k}") for k in range(self.n_pisos)]
        self.g_lp = [(self.G(f"lp_izq{k}"), self.G(f"lp_der{k}")) for k in range(self.n_pisos)]
        self.lp_x0 = {g: self.m.geom_pos[g, 0].copy() for par in self.g_lp for g in par}
        self.g_cab = [self.G(n) for n in ("cab_izq", "cab_techo")]
        self.g_lamp = {n: self.G(f"lamp_{n}") for n in ("k1", "k2", "cadena", "fallo")}
        self.g_freno = self.G("freno")
        self.b_cab = mujoco.mj_name2id(self.m, mujoco.mjtObj.mjOBJ_BODY, "cabina")
        self.m_cab0 = float(self.m.body_mass[self.b_cab])
        self.fric_guias = float(p["cabina.friccion_guias"])
        red, rp = p["puertas.reduccion_operador"], p["puertas.radio_polea_operador"]
        self.f_por_amp = red / rp * 0.8          # N por (A·Nm/A) en la hoja: F = kt·I·red/r_p·η
        self.i_max_puerta = 3.0                  # A, límite de corriente del operador (supuesto)
        self.f_max_hoja = p["puertas.motor_kt"] * self.i_max_puerta * self.f_por_amp / 2
        self.dt = self.m.opt.timestep
        self.colores_base = self.m.geom_rgba.copy()
        self.colocar(0.0)

    # ------------------------------------------------------------ estado
    def colocar(self, z, puerta_abierta=True):
        self.d.qpos[:] = 0
        self.d.qpos[self.qa["j_cabina"]] = z
        self.d.qpos[self.qa["j_cw"]] = -z
        self.d.qpos[self.qa["j_polea"]] = -z / self.p["traccion.radio_polea"]
        x = self.carrera if puerta_abierta else 0.0
        self.d.qpos[self.qa["j_hoja_izq"]] = self.d.qpos[self.qa["j_hoja_der"]] = x
        self.d.qvel[:] = 0
        self._puertas_piso()
        self.mj.mj_forward(self.m, self.d)

    @property
    def z(self):
        return float(self.d.qpos[self.qa["j_cabina"]])

    @property
    def v(self):
        return float(self.d.qvel[self.va["j_cabina"]])

    @property
    def x_puerta(self):
        return float(self.d.qpos[self.qa["j_hoja_izq"]])

    def fijar_carga(self, carga_kg):
        self.carga = carga_kg
        self.m.body_mass[self.b_cab] = self.m_cab0 + carga_kg
        n = int(round(carga_kg / 75))
        for k, (gc, gh) in enumerate(self.g_pax):
            a = 1.0 if k < n else 0.0
            self.m.geom_rgba[gc, 3] = self.m.geom_rgba[gh, 3] = a

    def fijar_puerta(self, friccion_N, kt):
        """Estado de degradación del operador de puertas (fricción de rodillos y constante de par)."""
        for dof in self.dof_hojas:
            self.m.dof_frictionloss[dof] = friccion_N / 2
        self.f_max_hoja = kt * self.i_max_puerta * self.f_por_amp / 2
        self.m.actuator_ctrlrange[1:3] = [[-self.f_max_hoja, self.f_max_hoja]] * 2

    def preparar_ciclo(self, c):
        self.fijar_carga(c.carga_kg)
        self.llamadas([k == c.piso_destino for k in range(self.n_pisos)])
        self.fijar_puerta(c.friccion_puerta_N, c.kt_puerta)

    def freno(self, aplicado: bool):
        """Freno mecánico: fricción seca grande en la junta de la cabina (sostiene el desbalance)."""
        self.m.dof_frictionloss[self.va["j_cabina"]] = F_FRENO if aplicado else self.fric_guias
        self.m.geom_rgba[self.g_freno] = (.85, .2, .2, 1) if aplicado else self.colores_base[self.g_freno]

    # ------------------------------------------------------------ señales visibles
    def llamadas(self, activas):
        for k, g in enumerate(self.g_boton):
            self.m.geom_rgba[g] = (1.0, 0.62, 0.15, 1) if activas[k] else self.colores_base[g]

    def lamparas(self, k1=False, k2=False, cadena=True, fallo=False):
        col = {"k1": (.2, .85, .35, 1), "k2": (.2, .85, .35, 1), "cadena": (.2, .85, .35, 1), "fallo": (.95, .2, .2, 1)}
        for n, on in (("k1", k1), ("k2", k2), ("cadena", cadena), ("fallo", fallo)):
            g = self.g_lamp[n]
            self.m.geom_rgba[g] = col[n] if on else self.colores_base[g]

    def color_cabina(self, estado):
        rgba = {"EN SERVICIO": None, "MANTENIMIENTO": (.95, .70, .20, 1), "FALLO": (.85, .25, .25, 1)}.get(estado)
        for g in self.g_cab:
            self.m.geom_rgba[g] = self.colores_base[g] if rgba is None else rgba

    def _puertas_piso(self):
        """Las puertas de piso de la parada alineada con la cabina se abren con las de cabina."""
        z = float(self.d.qpos[self.qa["j_cabina"]])
        x = float(self.d.qpos[self.qa["j_hoja_izq"]])
        piso = int(round(z / self.h))
        alineada = abs(z - piso * self.h) < 0.06
        for k, (gi, gd) in enumerate(self.g_lp):
            xa = x if (alineada and k == piso) else 0.0
            self.m.geom_pos[gi, 0] = self.lp_x0[gi] - xa
            self.m.geom_pos[gd, 0] = self.lp_x0[gd] + xa
        for k, g in enumerate(self.g_ind):
            self.m.geom_rgba[g] = (1.0, .55, .12, 1) if k == piso else self.colores_base[g]

    # ------------------------------------------------------------ dinámica
    def paso(self, z_ref, v_ref, f_ff, x_hoja_ref, v_hoja_ref, f_hoja_ff):
        """Seguimiento de una referencia (animación de ciclos y verificación cruzada con el modelo Python)."""
        d = self.d
        z, v = d.qpos[self.qa["j_cabina"]], d.qvel[self.va["j_cabina"]]
        d.ctrl[0] = f_ff + 4.0e5 * (z_ref - z) + 6.0e4 * (v_ref - v)
        for k, n in enumerate(("j_hoja_izq", "j_hoja_der")):
            x, vx = d.qpos[self.qa[n]], d.qvel[self.va[n]]
            d.ctrl[1 + k] = f_hoja_ff / 2 + 4000 * (x_hoja_ref - x) + 300 * (v_hoja_ref - vx)
        self.mj.mj_step(self.m, d)
        return (float(d.qpos[self.qa["j_cabina"]]), float(d.qvel[self.va["j_cabina"]]),
                float(d.qpos[self.qa["j_hoja_izq"]]), float(d.actuator_force[0]),
                abs(float(d.actuator_force[1])) >= self.f_max_hoja * 0.999)

    def paso_fuerzas(self, f_traccion, f_hoja):
        """Paso con fuerzas de accionamiento directas (tiempo real: las calcula el variador/operador)."""
        self.d.ctrl[0] = f_traccion
        self.d.ctrl[1] = self.d.ctrl[2] = f_hoja / 2
        self.mj.mj_step(self.m, self.d)

    def actualizar_visual(self):
        """Elementos solo visuales (puertas de piso, indicador de piso): una vez por cuadro, no por paso."""
        self._puertas_piso()

    def saturada(self):
        return abs(float(self.d.actuator_force[1])) >= self.f_max_hoja * 0.999

    # ------------------------------------------------------------ imagen
    def _renderer(self, ancho, alto):
        if not self.renderizar:
            raise RuntimeError("Mundo3D creado sin render (modo sin cabeza)")
        if (ancho, alto) not in self._ren:
            self._ren[(ancho, alto)] = self.mj.Renderer(self.m, height=alto, width=ancho)
        return self._ren[(ancho, alto)]

    def imagen(self, camara=None, ancho=None, alto=None):
        ren = self._renderer(ancho or self.ancho, alto or self.alto)
        self._puertas_piso()
        cam = camara or self.camara
        if cam is None:
            self.cam.lookat[:] = (0.0, 0.0, self.d.qpos[self.qa["j_cabina"]] + 1.3)
            ren.update_scene(self.d, camera=self.cam)
        else:
            ren.update_scene(self.d, camera=cam)
        return ren.render()

    def cerrar(self):
        for r in self._ren.values():
            try:
                r.close()
            except Exception:
                pass
        self._ren.clear()


class Mundo2D:
    """Sustituto sin motor 3D, solo para pruebas del tablero (--sin-3d). Misma interfaz que Mundo3D."""

    def __init__(self, p, ancho=560, alto=720, renderizar=True, camara=None):
        self.p, self._z, self._v, self.xh, self.f = p, 0.0, 0.0, 0.0, 0.0
        self.dt, self.ancho, self.alto, self.estado = 0.002, ancho, alto, "EN SERVICIO"
        self.f_max_hoja = 1e9

    z = property(lambda s: s._z)
    v = property(lambda s: s._v)
    x_puerta = property(lambda s: s.xh)

    def colocar(self, z, puerta_abierta=True): self._z, self.xh = z, self.p["puertas.ancho_paso"] / 2
    def preparar_ciclo(self, c): self.c = c
    def color_cabina(self, estado): self.estado = estado
    def cerrar(self): pass

    def paso(self, z_ref, v_ref, f_ff, x_hoja_ref, v_hoja_ref, f_hoja_ff):
        self._z, self._v, self.xh, self.f = z_ref, v_ref, x_hoja_ref, f_ff
        return self._z, self._v, self.xh, self.f, False

    def imagen(self, camara=None, ancho=None, alto=None):
        ancho, alto = ancho or self.ancho, alto or self.alto
        img = np.full((alto, ancho, 3), 235, np.uint8)
        top = (self.p["edificio.n_paradas"] - 1) * self.p["edificio.altura_piso"] + 3
        y = int(alto * (1 - (self._z + 2.2) / top))
        col = {"EN SERVICIO": (150, 155, 165), "MANTENIMIENTO": (240, 180, 50), "FALLO": (215, 70, 70)}[self.estado]
        img[max(y, 0):max(y, 0) + 90, ancho // 2 - 60:ancho // 2 + 60] = col
        return img
