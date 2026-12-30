"""Ilustraciones del informe de condiciones de salud (PDF), en SVG de 240 x 150. Todo va con atributos: WeasyPrint no lee CSS dentro del SVG."""

NOCHE, AZUL, VERDE, CIELO, PALIDO, BLANCO, AMBAR = '#06303f', '#00668e', '#1ba87e', '#9cc3d2', '#d3e5ec', '#ffffff', '#ef9d3f'


def _c(x, y, r, color, mas=''):
    return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{color}" {mas}/>'


def _r(x, y, w, h, color, rx=0, mas=''):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{color}" {mas}/>'


def _l(d, color, grosor=4, mas=''):
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{grosor}" stroke-linecap="round" stroke-linejoin="round" {mas}/>'


def _p(d, color, mas=''):
    return f'<path d="{d}" fill="{color}" {mas}/>'


def _g(*partes):
    return f'<g>{"".join(partes)}</g>'


def persona(x, base, alto, color):
    """Busto de cabeza redonda, apoyado en `base` y centrado en x."""
    r, w, h = alto * .19, alto * .29, alto * .56
    return _c(round(x, 1), round(base - alto + r, 1), round(r, 1), color) + \
        _p(f'M{x - w:.1f} {base}V{base - h + w:.1f}A{w:.1f} {w:.1f} 0 0 1 {x + w:.1f} {base - h + w:.1f}V{base}Z', color)


def _chulo(x, y, color=BLANCO, t=1.0, grosor=4):
    return _l(f'M{x - 6 * t:.1f} {y}L{x - 1.5 * t:.1f} {y + 5 * t:.1f}L{x + 7 * t:.1f} {y - 5 * t:.1f}', color, grosor)


def _piso(y=128):
    return _l(f'M24 {y}H216', CIELO, 3)


def _corazon(x, y, t, color):
    return _p(f'M{x} {y + 14 * t:.1f}C{x - 26 * t:.1f} {y - 4 * t:.1f} {x - 14 * t:.1f} {y - 22 * t:.1f} {x} {y - 9 * t:.1f}'
              f'C{x + 14 * t:.1f} {y - 22 * t:.1f} {x + 26 * t:.1f} {y - 4 * t:.1f} {x} {y + 14 * t:.1f}Z', color)


def _evaluaciones():
    filas = ''.join(_c(92, y, 9, VERDE) + _chulo(92, y, t=.75, grosor=3) + _r(108, y - 4, w, 8, PALIDO, 4)
                    for i, (y, w) in enumerate(((58, 46), (84, 36), (110, 42))))
    return _r(66, 22, 104, 112, AZUL, 10) + _r(73, 34, 90, 93, BLANCO, 5) + _r(98, 14, 40, 18, NOCHE, 7) + filas + \
        _g(_c(188, 44, 22, NOCHE), _l('M188 32V44L196 50', BLANCO, 4))


def _conceptos():
    lineas = ''.join(_r(68, y, w, 7, PALIDO, 3.5) for y, w in ((44, 62), (58, 74), (72, 52)))
    return _r(54, 18, 104, 118, BLANCO, 8, f'stroke="{CIELO}" stroke-width="3"') + _r(68, 28, 40, 8, AZUL, 4) + lineas + \
        _l('M68 114C76 98 84 122 92 108S108 112 116 106', NOCHE, 3) + \
        _g(_c(162, 98, 30, VERDE), _c(162, 98, 23, 'none', f'stroke="{BLANCO}" stroke-width="2.5"')) + _chulo(162, 98, t=1.5, grosor=6)


def _igualdad():
    return _piso() + persona(72, 128, 82, AZUL) + persona(168, 128, 82, VERDE) + \
        _g(_c(120, 66, 20, NOCHE), _l('M111 61H129M111 71H129', BLANCO, 5))


def _edades():
    return _piso() + _g(persona(56, 128, 54, CIELO)) + _g(persona(106, 128, 70, VERDE)) + \
        _g(persona(162, 128, 84, AZUL)) + _l('M36 60C70 36 120 30 188 24', AMBAR, 4) + _l('M179 17L189 24L181 33', AMBAR, 4)


def _familia():
    return _piso() + _p('M52 68L120 18L188 68V128H52Z', BLANCO, f'stroke="{CIELO}" stroke-width="3" stroke-linejoin="round"') + \
        _l('M42 74L120 17L198 74', NOCHE, 8) + persona(96, 128, 56, AZUL) + persona(144, 128, 56, VERDE) + persona(120, 128, 34, AMBAR) + \
        _corazon(120, 60, .75, AMBAR)


def _estudio():
    libros = ''.join(_g(_r(x, y, w, 17, c, 4), _r(x + 10, y + 5, w - 34, 3, BLANCO, 1.5, 'opacity=".55"'))
                     for i, (x, y, w, c) in enumerate(((62, 111, 116, AZUL), (72, 92, 100, VERDE), (66, 73, 96, CIELO))))
    return _piso() + libros + _g(_p('M120 22L170 42L120 62L70 42Z', NOCHE), _p('M94 53V66C104 75 136 75 146 66V53L120 63Z', NOCHE), _l('M166 43V64', AMBAR, 3), _c(166, 67, 4, AMBAR))


def _ciudad():
    torres = ''.join(_r(x, 128 - h, w, h, c, 3) + ''.join(_r(x + 6 + j * 11, 128 - h + 9 + k * 14, 5, 7, BLANCO, 1, 'opacity=".75"') for j in range(int((w - 6) // 11)) for k in range(int((h - 10) // 14)))
                     for x, w, h, c in ((128, 30, 62, CIELO), (156, 32, 88, AZUL), (188, 26, 52, CIELO)))
    return _piso() + torres + _p('M30 98L52 80L74 98V128H30Z', VERDE) + _r(46, 108, 12, 20, BLANCO, 2) + \
        _l('M52 66C64 30 116 24 140 44', AMBAR, 4) + _g(_p('M52 72C40 56 38 50 38 45A14 14 0 0 1 66 45C66 50 64 56 52 72Z', NOCHE), _c(52, 45, 5.5, BLANCO))


def _oficio():
    return _piso() + persona(66, 128, 78, AZUL) + _p('M46 66A20 20 0 0 1 86 66Z', AMBAR) + _r(42, 63, 48, 6, AMBAR, 3) + \
        persona(122, 128, 78, VERDE) + _l('M105 66A17 17 0 0 1 139 66', NOCHE, 5) + _r(100, 60, 9, 16, NOCHE, 4) + _r(135, 60, 9, 16, NOCHE, 4) + _l('M139 76C139 86 132 88 126 87', NOCHE, 3) + \
        persona(178, 128, 78, CIELO) + _g(_r(160, 96, 36, 26, NOCHE, 4), _l('M171 96V90H185V96', NOCHE, 4), _r(175, 106, 6, 6, BLANCO, 1.5))


def _escudo_forma(x, y, t, color):
    return _p(f'M{x} {y - 42 * t:.1f}L{x + 35 * t:.1f} {y - 29 * t:.1f}V{y + 2 * t:.1f}C{x + 35 * t:.1f} {y + 24 * t:.1f} {x + 18 * t:.1f} {y + 37 * t:.1f} {x} {y + 44 * t:.1f}'
              f'C{x - 18 * t:.1f} {y + 37 * t:.1f} {x - 35 * t:.1f} {y + 24 * t:.1f} {x - 35 * t:.1f} {y + 2 * t:.1f}V{y - 29 * t:.1f}Z', color)


def _riesgos():
    def ficha(x, y, dibujo, i):
        return _g(_c(x, y, 19, BLANCO, f'stroke="{AMBAR}" stroke-width="3"'), dibujo)
    return persona(120, 128, 92, AZUL) + _piso() + \
        ficha(48, 42, _p('M48 30L60 51H36Z', AMBAR) + _r(46.7, 38, 2.6, 7, BLANCO, 1), 0) + \
        ficha(192, 42, _p('M195 28L183 45H191L188 56L201 39H193Z', NOCHE), 1) + \
        ficha(38, 98, _l('M30 98H33L36 90L41 106L44 98H47', NOCHE, 3), 2) + \
        ficha(202, 98, _p('M202 86C209 96 210 99 210 102A8 8 0 0 1 194 102C194 99 195 96 202 86Z', VERDE), 3)


def _espalda():
    vertebras = ''.join(_r(-6, -4.2, 12, 8.4, AMBAR if i > 3 else BLANCO, 3, f'transform="translate({94 - i * 1.6 + (i > 3) * (i - 3) * 1.2:.1f} {64 + i * 9.4:.1f})"') for i in range(7))
    return _piso(134) + _c(104, 34, 17, AZUL) + _p('M76 128C70 100 74 62 98 54C120 50 126 66 124 80L122 128Z', AZUL) + _l('M112 70L138 90L164 88', AZUL, 13) + \
        _l('M104 122H146V134', AZUL, 15) + _r(156, 92, 58, 6, NOCHE, 3) + _r(200, 98, 6, 36, NOCHE) + _r(176, 52, 34, 26, NOCHE, 4) + _r(180, 56, 26, 18, CIELO, 2) + _r(190, 78, 6, 14, NOCHE) + \
        _r(66, 129, 58, 7, NOCHE, 3) + vertebras + _c(86, 110, 17, 'none', f'stroke="{AMBAR}" stroke-width="3.5"') + \
        _l('M56 98L46 92M54 112H42M56 126L46 132', AMBAR, 4)


def _oido():
    ondas = ''.join(_l(f'M{66 - i * 16} {75 - 14 - i * 9}Q{52 - i * 18} 75 {66 - i * 16} {75 + 14 + i * 9}', AMBAR, 5) for i in range(3))
    return ondas + _p('M96 66C94 34 118 18 142 20C172 22 188 46 182 74C178 92 162 96 158 112C154 130 128 138 116 122C110 114 114 104 118 100C104 96 97 84 96 66Z', AZUL) + \
        _l('M116 66C114 46 128 38 142 39C158 41 166 54 162 70C158 82 146 84 142 98', BLANCO, 6) + _l('M134 74C130 64 138 58 144 62', BLANCO, 5)


def _ojo():
    return _p('M28 78C60 36 128 36 160 78C128 120 60 120 28 78Z', BLANCO, f'stroke="{NOCHE}" stroke-width="5" stroke-linejoin="round"') + \
        _g(_c(94, 78, 26, AZUL), _c(94, 78, 12, NOCHE), _c(102, 69, 5, BLANCO)) + \
        _r(174, 24, 46, 102, BLANCO, 5, f'stroke="{CIELO}" stroke-width="3"') + _l('M190 36H204M190 36V52M190 44H201M190 52H204', NOCHE, 4) + \
        _l('M185 64H193M185 64V74M185 74H193M185 69H191M201 64V74M201 64H209M201 69H207', AZUL, 2.5) + \
        ''.join(_r(184 + i * 10, y, 6, a, CIELO, 1) for y, a in ((86, 6), (99, 4), (109, 3)) for i in range(3))


def _corazon_escena():
    return _corazon(120, 82, 3.1, AZUL) + _l('M22 82H78L90 60L106 108L122 52L136 92L144 82H218', AMBAR, 5)


def _movimiento():
    return _piso(132) + _g(_c(136, 34, 14, AZUL), _l('M128 56L112 86', AZUL, 17), _l('M130 56L150 72L168 62', AZUL, 9), _l('M122 56L98 62L90 80', AZUL, 9),
                           _l('M114 88L138 100L132 126', AZUL, 11), _l('M110 88L96 110L72 112', AZUL, 11)) + \
        _l('M30 58H70M20 78H60M34 98H58', VERDE, 5) + _corazon(196, 50, 1.1, AMBAR)


def _copa():
    return _piso(134) + _p('M58 28H112C112 62 104 78 85 78S58 62 58 28Z', BLANCO, f'stroke="{NOCHE}" stroke-width="4"') + _p('M63 48H107C104 66 98 73 85 73S66 66 63 48Z', AMBAR) + \
        _l('M85 80V130M66 132H104', NOCHE, 5) + _r(142, 62, 46, 70, CIELO, 6, 'opacity=".55"') + _r(142, 62, 46, 70, 'none', 6, f'stroke="{AZUL}" stroke-width="4"') + _r(146, 84, 38, 44, AZUL, 4) + \
        _p('M165 18C174 32 176 36 176 40A11 11 0 0 1 154 40C154 36 156 32 165 18Z', AZUL)


def _mente():
    return _p('M72 134V114C52 104 44 86 46 66C48 38 72 20 102 22C132 24 150 44 150 70L162 90C164 94 162 97 157 97H150V108C150 116 145 120 137 120H122V134Z', AZUL) + \
        _l('M80 74C72 52 104 40 116 54C128 70 96 88 88 72C80 54 118 48 122 66C124 82 104 84 102 72', BLANCO, 4.5) + \
        _g(_c(190, 48, 20, VERDE), _c(180, 66, 4, VERDE), _l('M181 48C185 42 189 54 193 48S198 46 200 48', BLANCO, 3.5))


def _balanza():
    def plato(x, dibujo):
        return _l(f'M{x} 44L{x - 24} 84M{x} 44L{x + 24} 84', CIELO, 3) + _p(f'M{x - 32} 84H{x + 32}C{x + 28} 102 {x - 28} 102 {x - 32} 84Z', NOCHE) + dibujo
    return _l('M120 26V128M88 132H152', NOCHE, 7) + _g(_l('M58 44H182', NOCHE, 6), plato(58, _r(44, 64, 28, 19, AZUL, 3) + _l('M52 64V58H64V64', AZUL, 3)), plato(182, _corazon(182, 70, .85, AMBAR))) + _c(120, 28, 8, VERDE)


def _bascula():
    marcas = ''.join(_l(f'M{120 + 50 * a:.1f} {86 - 50 * b:.1f}L{120 + 43 * a:.1f} {86 - 43 * b:.1f}', NOCHE, 3) for a, b in ((-.94, .34), (-.64, .77), (0, 1), (.64, .77), (.94, .34)))
    return _r(48, 22, 144, 112, AZUL, 20) + _p('M62 90A58 58 0 0 1 178 90Z', BLANCO) + marcas + _l('M120 86L142 54', AMBAR, 5) + _c(120, 87, 8, NOCHE) + \
        _r(76, 104, 34, 20, CIELO, 8) + _r(130, 104, 34, 20, CIELO, 8)


def _laboratorio():
    tubo = lambda x, alto, c, i: _r(x, 26, 28, 96, BLANCO, 14, f'stroke="{NOCHE}" stroke-width="4"') + _p(f'M{x + 4} {118 - alto}H{x + 24}V108A10 10 0 0 1 {x + 4} 108Z', c) + _r(x - 5, 20, 38, 9, NOCHE, 4)
    return _r(46, 60, 148, 9, CIELO, 4) + tubo(62, 40, AZUL, 0) + tubo(106, 62, AMBAR, 1) + tubo(150, 30, VERDE, 2) + _r(40, 128, 160, 9, NOCHE, 4)


def _lupa():
    return _r(48, 18, 98, 118, BLANCO, 8, f'stroke="{CIELO}" stroke-width="3"') + _r(60, 30, 44, 8, AZUL, 4) + ''.join(_r(60, y, w, 6, PALIDO, 3) for y, w in ((48, 72), (60, 60), (108, 70), (120, 46))) + \
        _g(_l('M164 104L190 132', NOCHE, 12), _c(142, 82, 32, BLANCO, f'stroke="{NOCHE}" stroke-width="7"'), _l('M118 82H128L134 68L144 96L151 82H166', AMBAR, 4.5))


def _escudo():
    return _piso() + persona(58, 128, 56, CIELO) + persona(182, 128, 56, CIELO) + _g(_escudo_forma(120, 74, 1.25, AZUL), _escudo_forma(120, 74, 1.02, VERDE)) + _chulo(120, 74, t=2.8, grosor=9)


def _voz():
    barras = ''.join(_r(132 + i * 14, 75 - a / 2, 7, a, AMBAR if i % 2 else VERDE, 3.5) for i, a in enumerate((26, 54, 80, 46, 64, 24)))
    return _r(60, 20, 38, 66, AZUL, 19) + _l('M48 68C48 112 110 112 110 68', NOCHE, 6) + _l('M79 102V126M60 130H98', NOCHE, 6) + _l('M70 42H88M70 54H88', BLANCO, 3) + barras


def _herencia():
    return _l('M66 52V72H174V52M120 72V92', CIELO, 5) + _g(_c(66, 36, 24, AZUL), persona(66, 54, 32, BLANCO)) + _g(_c(174, 36, 24, VERDE), persona(174, 54, 32, BLANCO)) + \
        _g(_c(120, 112, 27, NOCHE), _corazon(120, 113, .9, AMBAR))


_ESCENAS = {'evaluaciones': _evaluaciones, 'conceptos': _conceptos, 'igualdad': _igualdad, 'edades': _edades, 'familia': _familia, 'estudio': _estudio, 'ciudad': _ciudad,
            'oficio': _oficio, 'riesgos': _riesgos, 'espalda': _espalda, 'oido': _oido, 'ojo': _ojo, 'corazon': _corazon_escena, 'movimiento': _movimiento, 'copa': _copa,
            'mente': _mente, 'balanza': _balanza, 'bascula': _bascula, 'laboratorio': _laboratorio, 'lupa': _lupa, 'escudo': _escudo, 'voz': _voz, 'herencia': _herencia}


def escena(nombre):
    return f'<svg class="escena" viewBox="0 0 240 150" xmlns="http://www.w3.org/2000/svg">{_ESCENAS[nombre]()}</svg>'


def de_cada_diez(porcentaje):
    """Diez personas; se llenan en la proporción del dato. La última puede quedar a medias."""
    partes = []
    for i in range(10):
        x, lleno = 12 + i * 24, max(0, min(1, porcentaje / 10 - i))
        partes.append(persona(x, 40, 38, PALIDO))
        if lleno > .04:
            # El relleno sube desde los pies: la misma figura en AZUL, cortada a la altura que toca
            corte = 40 - 38 * lleno
            partes.append(f'<clipPath id="ID{i}"><rect x="{x - 12}" y="{corte:.1f}" width="24" height="{38 * lleno:.1f}"/></clipPath>' if lleno < 1 else '')
            partes.append(_g(f'<g clip-path="url(#ID{i})">{persona(x, 40, 38, AZUL)}</g>' if lleno < 1 else persona(x, 40, 38, AZUL)))
    marca = f'd{int(round(porcentaje * 10))}-'  # el recorte solo depende del dato: dos iguales pueden compartir id
    return f'<svg class="diez" viewBox="0 0 240 42" xmlns="http://www.w3.org/2000/svg">{"".join(partes).replace("ID", marca)}</svg>'
