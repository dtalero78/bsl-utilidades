"""Análisis de cada gráfico del informe de condiciones de salud: qué dice el dato de ESTA población, qué riesgos implica, qué exige la
norma y qué hacer. Las lecturas salen solo de cifras que ya se publican (informe_salud): aquí no entra ningún dato nuevo.

Normas y afirmaciones de salud revisadas el 30-dic-2026 en los normogramas y en OMS, NIOSH, CDC y AAO. Antes de citar una norma aquí hay que
leer su texto y agregarla al marco legal (TEORIA['marcoLegal']); la prueba test_toda_norma_citada_esta_en_el_marco_legal lo exige."""
import re

from informe_salud import PREVALENCIA_RELEVANTE, SCL90_ESPERADO, _POR_CARGO, fmt
from informe_escenas import de_cada_diez, escena

NORMAS = {
    'cst10': ('Código Sustantivo del Trabajo, art. 10', 'Todos los trabajadores y trabajadoras son iguales ante la ley y tienen la misma protección y garantías.'),
    'cst60': ('Código Sustantivo del Trabajo, art. 60', 'Prohíbe presentarse al trabajo embriagado o bajo el efecto de drogas; según la Corte Constitucional (C-636 de 2016), cuando afecta directamente el desempeño.'),
    'l1496': ('Ley 1496 de 2011', 'Garantiza la igualdad salarial entre mujeres y hombres; las empresas llevan un registro de cargos por sexo, funciones y remuneración.'),
    'l2365': ('Ley 2365 de 2024, art. 11', 'El empleador debe prevenir, investigar y sancionar el acoso sexual, con una política interna y rutas de atención.'),
    'l931': ('Ley 931 de 2004, art. 2', 'No se puede exigir a los aspirantes un rango de edad: cuentan los méritos, la experiencia y la profesión.'),
    'l2114': ('Ley 2114 de 2021', 'Regula las licencias de maternidad y paternidad y la licencia parental compartida.'),
    'l2191': ('Ley 2191 de 2022, arts. 4 y 5', 'Todo empleador debe tener una política de desconexión laboral y garantizar el descanso y la vida personal y familiar.'),
    'l2466': ('Ley 2466 de 2025, art. 46', 'Trabajador y empleador pueden acordar horarios flexibles por responsabilidades de cuidado familiar certificadas; la solicitud se responde en máximo 15 días hábiles.'),
    'l1221': ('Ley 1221 de 2008, art. 6', 'El puesto del teletrabajador debe estar incluido en los programas de salud ocupacional de la empresa.'),
    'l1562a': ('Ley 1562 de 2012, art. 3', 'Es accidente de trabajo el que ocurre entre la residencia y el trabajo cuando el empleador suministra el transporte.'),
    'l1562e': ('Ley 1562 de 2012, art. 4', 'Es enfermedad laboral la contraída por la exposición a factores de riesgo inherentes al trabajo o al medio en que se labora.'),
    'l1503': ('Ley 1503 de 2011, art. 12', 'Debe tener Plan Estratégico de Seguridad Vial la empresa con más de diez vehículos o que contrate o administre conductores.'),
    'l361': ('Ley 361 de 1997, art. 26', 'Nadie puede ser despedido por su discapacidad sin autorización de la oficina de Trabajo.'),
    'l1335': ('Ley 1335 de 2009, arts. 19 y 20', 'Prohíbe consumir tabaco en las áreas cerradas de los lugares de trabajo; la Ley 2354 de 2024 lo extiende a vapeadores.'),
    'l1355': ('Ley 1355 de 2009, art. 1', 'Declara la obesidad enfermedad crónica de salud pública, relacionada con enfermedades cardíacas, hipertensión y diabetes.'),
    'l2460': ('Ley 2460 de 2025, art. 9', 'Las empresas deben implementar medidas que contribuyan al bienestar y la salud mental durante la jornada.'),
    'l1090': ('Ley 1090 de 2006, arts. 23 y 26', 'El psicólogo guarda secreto profesional, también en los informes que pide una organización.'),
    'l1581': ('Ley 1581 de 2012, arts. 5 y 6', 'Los datos de salud son sensibles: solo pueden tratarse con autorización o en los casos que permite la ley.'),
    'd1072cap': ('Decreto 1072 de 2015, art. 2.2.4.6.11', 'La empresa debe tener un programa de capacitación en seguridad y salud para todos los niveles, revisado cada año.'),
    'd1072perfil': ('Decreto 1072 de 2015, art. 2.2.4.6.12', 'El empleador mantiene actualizado el informe de condiciones de salud junto con el perfil sociodemográfico.'),
    'd1072com': ('Decreto 1072 de 2015, art. 2.2.4.6.14', 'El empleador debe tener canales para informar, recibir y atender inquietudes sobre seguridad y salud.'),
    'd1072pel': ('Decreto 1072 de 2015, art. 2.2.4.6.15', 'El empleador identifica los peligros y evalúa los riesgos de todos los procesos y trabajadores, y lo actualiza mínimo cada año.'),
    'd1072con': ('Decreto 1072 de 2015, art. 2.2.4.6.24', 'Los riesgos se controlan en este orden: eliminar, sustituir, controles de ingeniería, administrativos y, como complemento, protección personal.'),
    'd1072vig': ('Decreto 1072 de 2015, art. 2.2.4.6.24, par. 3', 'El empleador vigila la salud de los trabajadores con evaluaciones médicas y programas de vigilancia epidemiológica.'),
    'd728': ('Decreto 728 de 2025', 'Obliga a prevenir el consumo de sustancias y los problemas de salud mental en el trabajo, con asesoría de la ARL y reserva de la información.'),
    'd1295': ('Decreto Ley 1295 de 1994, art. 62', 'El empleador debe informar a los trabajadores los riesgos a los que pueden verse expuestos.'),
    'd1477': ('Decreto 1477 de 2014', 'Agrupa los factores de riesgo de las enfermedades laborales en químicos, físicos, biológicos, psicosociales y ergonómicos.'),
    'd1477osteo': ('Decreto 1477 de 2014', 'La tabla de enfermedades laborales incluye el lumbago y el túnel carpiano, según la exposición. Figurar en ella no prueba el origen de un caso.'),
    'd1477voz': ('Decreto 1477 de 2014', 'La tabla de enfermedades laborales incluye la disfonía y los nódulos, según la exposición. Figurar en ella no prueba el origen de un caso.'),
    'd1477ruido': ('Decreto 1477 de 2014', 'La tabla de enfermedades laborales incluye la pérdida auditiva por ruido, según la exposición. Figurar en ella no prueba el origen de un caso.'),
    'r1843tipos': ('Resolución 1843 de 2025, arts. 8 a 15', 'Define las evaluaciones obligatorias (preingreso, periódicas, egreso, posincapacidad, retorno y seguimiento) y su periodicidad.'),
    'r1843paga': ('Resolución 1843 de 2025, art. 5', 'El empleador paga las evaluaciones y programa las periódicas dentro de la jornada laboral.'),
    'r1843rec': ('Resolución 1843 de 2025, art. 5, lit. f', 'El empleador adapta las condiciones de trabajo según las recomendaciones o restricciones, en máximo 20 días hábiles.'),
    'r1843con': ('Resolución 1843 de 2025, art. 19', 'El concepto incluye las recomendaciones o restricciones y su duración; la historia clínica no se envía al empleador.'),
    'r1843dx': ('Resolución 1843 de 2025, art. 20', 'El diagnóstico de salud es general, sin datos individualizados, y sirve para implementar acciones de mejora.'),
    'r1843vig': ('Resolución 1843 de 2025, art. 5, lit. e', 'El empleador implementa sistemas de vigilancia epidemiológica según sus riesgos y el diagnóstico de condiciones de salud.'),
    'r1843hab': ('Resolución 1843 de 2025, arts. 5 y 25', 'El empleador realiza campañas para prevenir la farmacodependencia, el alcoholismo y el tabaquismo.'),
    'r1843pau': ('Resolución 1843 de 2025, art. 5, lit. h', 'El empleador implementa un programa de pausas activas durante la jornada laboral.'),
    'r1843res': ('Resolución 1843 de 2025, arts. 30 y 31', 'La historia clínica ocupacional es confidencial y la custodia la IPS: la empresa no puede tener copia, salvo las excepciones de la norma.'),
    'r1843rem': ('Resolución 1843 de 2025, art. 27', 'Si se sospecha o diagnostica una enfermedad, laboral o común, el médico remite al trabajador a los servicios de salud.'),
    'r0312des': ('Resolución 0312 de 2019, estándar 3.1.1', 'La empresa mantiene actualizados la descripción sociodemográfica y el diagnóstico de condiciones de salud.'),
    'r0312pyp': ('Resolución 0312 de 2019, estándar 3.1.2', 'Las actividades de promoción y prevención se definen según las prioridades del diagnóstico de salud y los riesgos.'),
    'r2400carga': ('Resolución 2400 de 1979, art. 392', 'Fija la carga compacta máxima que puede levantar una persona: 25 kg, y 12,5 kg para las mujeres.'),
    'r2400ruido': ('Resolución 2400 de 1979, art. 88', 'El nivel máximo admisible de ruido continuo en los lugares de trabajo es de 85 decibeles.'),
    'r2400control': ('Resolución 2400 de 1979, art. 90', 'El ruido se controla en la fuente, entre la fuente y la persona, con menos tiempo de exposición y con protección personal.'),
    'r2400luz': ('Resolución 2400 de 1979, art. 79', 'Todo lugar de trabajo debe tener iluminación adecuada a la labor, natural o artificial, sin deslumbramientos.'),
    'retilap': ('Resolución 40286 de 2026 (RETILAP)', 'Fija los requisitos técnicos de la iluminación en instalaciones nuevas, ampliadas o modernizadas.'),
    'r2844osteo': ('Resolución 2844 de 2007', 'Adopta guías de obligatoria referencia sobre dolor lumbar, hombro doloroso y lesiones de los miembros superiores.'),
    'r2844ruido': ('Resolución 2844 de 2007', 'Adopta la guía de obligatoria referencia para prevenir, detectar y manejar la pérdida auditiva por ruido en el trabajo.'),
    'r2646': ('Resolución 2646 de 2008, arts. 6 a 8', 'El empleador identifica y evalúa los factores psicosociales del trabajo, de fuera del trabajo y de la persona.'),
    'r2764': ('Resolución 2764 de 2022, art. 3', 'La batería de riesgo psicosocial se aplica cada año si el riesgo es alto y cada dos años si es medio o bajo.'),
    'r3280': ('Resolución 3280 de 2018', 'Las EPS deben ofrecer a los adultos el tamizaje de riesgo cardiovascular y metabólico, con glicemia y perfil lipídico.'),
}

# escena, contexto de la lectura, riesgos, normas y acciones de cada gráfico
_F = {
    'evaluaciones': ('evaluaciones', 'Un examen que no se hace puede dejar sin detectar una alteración que empieza.',
        ['Una inasistencia deja a la persona sin control de los riesgos de su cargo.', 'Sin examen de egreso no queda constancia de cómo salió el trabajador.', 'Volver de una incapacidad larga sin evaluación puede agravar la lesión.'],
        ['r1843tipos', 'r1843paga'], ['Reprogramar a quienes no asistieron y dejar registro de cada citación.', 'Citar dentro de la jornada y avisar con anticipación.', 'Tener un calendario de periódicos por cargo, según sus peligros.']),
    'conceptos': ('conceptos', 'Un concepto con recomendaciones no impide trabajar: indica qué hay que ajustar para que el trabajo no afecte la salud.',
        ['Una recomendación que no se cumple puede agravar la condición y generar responsabilidad para la empresa.', 'Los conceptos aplazados dejan una decisión sin tomar.', 'Usar el concepto para excluir a alguien puede ser discriminación.'],
        ['r1843rec', 'r1843con', 'l361'], ['Llevar un registro de recomendaciones con responsable, fecha y cierre.', 'Informar a cada jefe qué debe ajustar, sin revelar el diagnóstico.', 'Verificar en la siguiente evaluación si la medida funcionó.']),
    'genero': ('igualdad', 'Los puestos, los elementos de protección y las campañas de salud deben servirles a hombres y a mujeres.',
        ['Un puesto o un elemento de protección de talla única se ajusta mal a parte del personal.', 'La doble jornada de trabajo y cuidado aumenta la fatiga.', 'El acoso y la desigualdad son factores de riesgo psicosocial.'],
        ['cst10', 'l1496', 'l2365'], ['Comprar elementos de protección en varias tallas y ajustar los puestos a cada persona.', 'Divulgar la ruta de atención del acoso sexual.', 'Incluir la salud de hombres y mujeres en las campañas de prevención.']),
    'edad': ('edades', 'La edad orienta la prevención: cada etapa de la vida laboral necesita apoyos distintos.',
        ['Quien empieza un oficio necesita más inducción para no accidentarse.', 'Con la edad son más frecuentes la hipertensión, la diabetes y los cambios de visión y audición.', 'Una población joven acumulará muchos años de exposición si no se controla desde ahora.'],
        ['l931', 'd1072cap'], ['Reforzar la inducción y el acompañamiento de los primeros meses.', 'Ofrecer control cardiovascular y visual, sobre todo desde los 40 años.', 'Formar equipos con personas de distintas edades.']),
    'estadoCivil': ('familia', 'La red familiar influye en el descanso, en el apoyo ante una enfermedad y en las cargas fuera del trabajo.',
        ['Quien tiene poca red de apoyo se recupera con más dificultad de una crisis.', 'Las tensiones familiares y económicas afectan el sueño y la concentración.', 'Los turnos y las horas extra compiten con la vida en familia.'],
        ['r2646', 'l2191'], ['Publicar los turnos con anticipación.', 'Aplicar la política de desconexión y revisar las horas extra.', 'Incluir a las parejas y familias en las actividades de bienestar.']),
    'nivelEducativo': ('estudio', 'El nivel educativo indica cómo conviene comunicar los riesgos para que el mensaje llegue a todos.',
        ['Una instrucción de seguridad que no se entiende no protege.', 'Los procedimientos largos y técnicos se cumplen menos.', 'Sin oportunidades de aprender y avanzar, baja la satisfacción con el trabajo.'],
        ['d1072cap', 'd1072com'], ['Usar instrucciones cortas, con imágenes y demostración en el puesto.', 'Comprobar que se entendió, no solo que se firmó la asistencia.', 'Ofrecer rutas de formación y ascenso.']),
    'hijos': ('familia', 'Conocer cuántas personas tienen responsabilidades de cuidado ayuda a organizar horarios y programas de bienestar.',
        ['Los horarios rígidos dificultan conciliar trabajo y cuidado, y aumentan el estrés.', 'Las jornadas largas y los cambios de turno sin aviso reducen el descanso.', 'Si las licencias no se conocen, el derecho no se usa.'],
        ['l2466', 'l2114', 'l2191'], ['Acordar horarios flexibles con quienes certifiquen responsabilidades de cuidado.', 'Divulgar las licencias parentales y cómo pedirlas.', 'No usar esta información en decisiones de contratación o ascenso.']),
    'estrato': ('ciudad', 'El estrato es de la vivienda, no de la persona, y ayuda a prever dificultades de transporte, alimentación y acceso a servicios.',
        ['Los trayectos largos quitan tiempo de descanso.', 'Las dificultades económicas son una fuente frecuente de estrés.', 'El acceso a alimentación saludable y a espacios de ejercicio puede ser menor.'],
        ['d1072perfil', 'r0312des', 'r2646'], ['Divulgar para todos los servicios de la caja de compensación.', 'Facilitar alimentación saludable en el sitio de trabajo.', 'Tener en cuenta los trayectos al definir turnos y sedes.']),
    'ciudad': ('ciudad', 'Dónde vive la gente define cómo se le atiende y cuánto se desplaza.',
        ['Quien trabaja lejos de las sedes puede quedar sin inspección de su puesto.', 'El desplazamiento diario expone a accidentes de tránsito y fatiga.', 'La oferta de servicios de salud cambia de una ciudad a otra.'],
        ['l1221', 'l1562a', 'd1072perfil'], ['Definir la IPS y la ruta de urgencias de cada ciudad.', 'Incluir los puestos en casa en las inspecciones.', 'Llevar las campañas de salud también a las ciudades con menos personal.']),
    'hogar': ('familia', 'El tamaño del hogar habla del apoyo disponible y también de las cargas de cuidado.',
        ['Vivir solo puede significar menos apoyo ante una enfermedad.', 'En hogares numerosos el descanso y el espacio para trabajar en casa pueden ser menores.', 'Las enfermedades contagiosas se transmiten más en espacios compartidos.'],
        ['d1072perfil', 'r2646'], ['Mantener actualizado el contacto de emergencia de cada trabajador.', 'Revisar el espacio de trabajo de quienes laboran en casa.', 'Promover la vacunación y el autocuidado en familia.']),
    'mapa': ('ciudad', 'El mapa muestra dónde se concentran los trabajadores y ayuda a planear rutas, turnos y jornadas de salud.',
        ['Los trayectos largos aumentan la fatiga con la que se llega al trabajo.', 'La moto y la bicicleta exponen más a lesiones en un accidente de tránsito.', 'Los turnos que terminan de noche agregan riesgo en el regreso.'],
        ['l1503', 'l1562a'], ['Evaluar rutas o apoyos de transporte para las zonas con más personal, sobre todo de noche.', 'Dar formación en seguridad vial a peatones, ciclistas y motociclistas.', 'Considerar el trabajo a distancia en los cargos que lo permitan.']),
    'profesion': ('oficio', 'El oficio anticipa las exigencias del trabajo: no se expone igual quien conduce que quien atiende por teléfono.',
        ['Cada oficio tiene peligros propios que una medida general no cubre.', 'Asignar tareas distintas a la formación aumenta los errores.', 'Los oficios con pocas personas pueden quedar por fuera de la matriz de peligros.'],
        ['d1072pel', 'd1295'], ['Verificar que cada oficio esté en la matriz de peligros.', 'Entregar a la IPS el perfil de cada cargo para orientar los exámenes.', 'Capacitar según el oficio, no con un solo contenido para todos.']),
    'antecedentes': ('riesgos', 'Lo que una persona vivió en otros empleos cuenta: algunos efectos aparecen años después.',
        ['La exposición anterior a ruido, polvos o químicos puede manifestarse más tarde.', 'Una exposición nueva se suma a la que ya se traía.', 'Sin este registro es difícil estudiar el origen de una enfermedad.'],
        ['d1477', 'r1843tipos'], ['Tener en cuenta los antecedentes al definir los exámenes de cada persona.', 'Controlar la exposición actual a los mismos factores, sin limitar a nadie por su historia laboral.', 'La IPS conserva los exámenes de ingreso y los usa como punto de comparación.']),
    'exposicion': ('riesgos', 'Es la percepción de quienes hacen el trabajo, y suele señalar peligros que una inspección no ve.',
        ['Biomecánico: dolor y lesiones de espalda, hombros y manos.', 'Psicosocial: estrés, ansiedad y problemas de sueño.', 'Físico, químico, biológico y de seguridad: daños a la audición, la piel o los pulmones, infecciones y accidentes.'],
        ['d1072pel', 'd1072con', 'd1295'], ['Comparar esta percepción con la matriz de peligros y corregir las diferencias.', 'Aplicar los controles en su orden: primero la fuente y por último la protección personal.', 'Contarles a los trabajadores qué se hizo con lo que reportaron.']),
    'riesgosCargo': ('riesgos', 'Comparar cargos permite invertir primero donde la exposición es mayor.',
        ['Una medida igual para todos deja sin cubrir a los cargos más expuestos.', 'Un cargo puede sumar varios peligros, y sus efectos se combinan.', 'Los cambios de proceso crean peligros que aún no están en la matriz.'],
        ['d1072pel', 'd1072con', 'd1477'], ['Priorizar los cargos con los tonos más oscuros de la tabla.', 'Definir los exámenes periódicos según los peligros de cada cargo.', 'Actualizar la matriz cuando cambien los procesos o los equipos.']),
    'sintomasCargo': ('espalda', 'Un síntoma que se repite en un cargo es una alerta temprana: aparece antes que la enfermedad.',
        ['Posturas sostenidas, cargas y movimientos repetidos se asocian con dolor de espalda y hormigueos.', 'La molestia por ruido puede indicar exposición o volumen alto de la diadema.', 'Dormir mal aumenta la fatiga y el riesgo de accidentes.'],
        ['r2844osteo', 'r1843pau', 'r1843vig'], ['Inspeccionar primero los puestos de los cargos con más síntomas.', 'Dirigir las pausas activas a las molestias de cada cargo.', 'Repetir la medición en el siguiente período para saber si mejoró.']),
    'hallazgosCargo': ('lupa', 'A diferencia de los síntomas, estos hallazgos provienen del examen médico o de una prueba.',
        ['Una alteración sin control puede avanzar y volverse permanente.', 'Ver u oír mal aumenta los errores y los accidentes en tareas de precisión, conducción o maquinaria.', 'Varios casos en un mismo cargo obligan a revisar la exposición.'],
        ['r1843vig', 'r1843rem', 'd1477osteo'], ['Vincular los cargos con más hallazgos al sistema de vigilancia que corresponda.', 'Pedir a la IPS que confirme, sin nombres, que se hicieron las remisiones.', 'Medir la exposición (ruido, iluminación, ergonomía) en esos puestos.']),
    'sintomas': ('espalda', 'Son lo que la persona siente, aunque todavía no tenga un diagnóstico, y por eso sirven para actuar a tiempo.',
        ['El dolor lumbar se asocia con cargas, posturas forzadas o estáticas y vibración, y también con sedentarismo y sobrepeso.', 'El hormigueo en las manos puede ser síntoma de túnel carpiano y requiere valoración médica.', 'Dormir poco o mal aumenta la fatiga y el riesgo de accidentes.'],
        ['r2844osteo', 'r2400carga', 'r1843pau'], ['Revisar silla, altura de pantalla y apoyo de brazos en los puestos de oficina.', 'Implementar pausas activas dirigidas y enseñar a manejar cargas.', 'Ofrecer valoración a quienes tienen síntomas que persisten.']),
    'condiciones': ('corazon', 'Estos antecedentes no impiden trabajar, pero orientan qué controles y qué apoyo necesita la población.',
        ['La mayoría de las personas con hipertensión no siente síntomas: solo se sabe midiéndola.', 'Algunos medicamentos causan sueño y pueden hacer inseguro conducir u operar máquinas.', 'Fumar aumenta el riesgo cardiovascular y respiratorio.'],
        ['l1335', 'r1843hab', 'l1581'], ['Hacer jornadas de toma de presión y de asesoría para dejar de fumar.', 'Invitar a consultar con el médico si un medicamento da sueño y se hacen tareas de riesgo.', 'Tratar esta información con reserva y nunca para excluir a alguien.']),
    'familiares': ('herencia', 'Tener un familiar cercano con estas enfermedades aumenta la probabilidad de presentarlas, pero no significa que vayan a aparecer.',
        ['El antecedente se suma a otros factores que sí se pueden cambiar: peso, tabaco, sedentarismo.', 'Sin controles, la hipertensión y la diabetes pueden avanzar sin síntomas.'],
        ['r3280', 'l1581'], ['Promover que cada persona asista a los controles de su EPS.', 'Dirigir las campañas a los factores que se pueden cambiar.', 'No usar estos antecedentes en ninguna decisión laboral.']),
    'ejercicio': ('movimiento', 'La OMS recomienda a los adultos entre 150 y 300 minutos semanales de actividad física moderada, o su equivalente.',
        ['El sedentarismo aumenta el riesgo cardiovascular y de diabetes.', 'Estar quieto mucho tiempo se asocia con dolor de espalda.', 'La falta de ejercicio empeora el sueño y el manejo del estrés.'],
        ['r1843pau', 'l1355'], ['Ofrecer convenios con gimnasios o la caja de compensación.', 'Hacer pausas activas en todas las áreas, con líderes entrenados.', 'Proponer retos por equipos y facilitar el uso de la bicicleta.']),
    'licor': ('copa', 'Según la OMS, ningún nivel de consumo de alcohol es seguro para la salud.',
        ['El alcohol reduce los reflejos y la atención, también al día siguiente.', 'Conducir o trabajar en alturas o con máquinas bajo su efecto puede ser fatal.', 'El consumo frecuente puede ser una forma de manejar el estrés.'],
        ['r1843hab', 'd728', 'cst60'], ['Tener una política de prevención del consumo y divulgarla.', 'Ofrecer una ruta de ayuda confidencial, sin castigo por pedirla.', 'Evitar el licor en las actividades de la empresa.']),
    'audiometria': ('oido', 'La pérdida auditiva por ruido suele ser permanente, pero se puede prevenir.',
        ['Oír menos dificulta la comunicación y percibir alarmas o vehículos.', 'Algunos solventes, como el tolueno y el xileno, pueden aumentar el daño del ruido.', 'La pérdida avanza sin dolor y se nota tarde.'],
        ['r2400ruido', 'r2844ruido', 'd1477ruido'], ['Facilitar que la IPS confirme los tamizajes alterados con audiometría clínica.', 'Medir el ruido en los puestos expuestos, incluida la diadema.', 'Reducir el ruido en la fuente antes de recurrir a la protección auditiva.']),
    'agudos': ('oido', 'Las frecuencias agudas suelen ser las primeras en afectarse por el ruido, antes de que la persona note que oye menos.',
        ['Un umbral elevado puede ser el inicio de una pérdida auditiva.', 'La edad, los audífonos y el ruido fuera del trabajo también influyen.', 'Sin una audiometría inicial no se puede saber si hubo cambio.'],
        ['r2844ruido', 'r2400control'], ['Programar la audiometría en el control periódico, para que la IPS la compare con la de ingreso.', 'Limitar el volumen de las diademas y alternar el oído.', 'Dar pausas lejos del ruido en los puestos expuestos.']),
    'visual': ('ojo', 'Una buena corrección y una buena iluminación reducen el cansancio y los errores.',
        ['El uso prolongado de pantallas puede causar fatiga visual, ardor y dolor de cabeza.', 'Un defecto sin corregir aumenta el riesgo al conducir u operar máquinas.', 'Los reflejos y la mala luz obligan a forzar la vista y la postura.'],
        ['r2400luz', 'retilap'], ['Facilitar la consulta de optometría a quienes requieren corrección o revisión.', 'Medir la iluminación y ubicar las pantallas sin reflejos.', 'Hacer pausas frecuentes para mirar a lo lejos.']),
    'voz': ('voz', 'Quienes usan la voz de forma intensiva, como docentes y agentes telefónicos, tienen mayor probabilidad de presentar trastornos de la voz.',
        ['El uso prolongado sin descanso puede causar disfonía.', 'El ruido de fondo obliga a subir la voz.', 'El aire seco y la poca hidratación irritan la garganta.'],
        ['d1477voz', 'r1843rem'], ['Dar pausas de voz e hidratación en los cargos que hablan de forma continua.', 'Enseñar técnicas de cuidado de la voz.', 'Reducir el ruido de fondo y ajustar el volumen de las diademas.']),
    'imc': ('bascula', 'La OMS clasifica como sobrepeso un índice de 25 o más y como obesidad uno de 30 o más. Es una medida de grupo: no describe la salud de una persona por sí sola.',
        ['El exceso de peso se asocia con enfermedad cardiovascular, diabetes y dolor lumbar.', 'Aumenta el esfuerzo de rodillas y espalda en trabajos de pie o con carga.', 'El bajo peso también merece valoración médica.'],
        ['l1355', 'r0312pyp', 'r1843pau'], ['Ofrecer un programa de alimentación saludable y actividad física, voluntario.', 'Mejorar la oferta de cafeterías y máquinas dispensadoras.', 'Hacer seguimiento del indicador de grupo, sin señalar a nadie por su peso.']),
    'laboratorio': ('laboratorio', 'Un resultado fuera del rango es una señal para consultar: debe confirmarlo e interpretarlo el médico tratante.',
        ['El colesterol y la glicemia altos no suelen dar síntomas.', 'Mantenidos en el tiempo, aumentan el riesgo de infarto, enfermedad cerebrovascular y diabetes.', 'Los turnos nocturnos y comer a deshoras dificultan el control.'],
        ['r3280', 'l1355'], ['La IPS remite a la EPS los resultados fuera del rango; la empresa facilita el tiempo para asistir.', 'Promover que cada persona asista al control de su EPS.', 'Unir esta acción con las de peso, ejercicio y tabaco.']),
    'psico': ('mente', 'Es un tamizaje: muestra a qué parte de la población conviene ofrecerle una valoración, no quién tiene una enfermedad.',
        ['El malestar emocional que no se atiende afecta el sueño, la concentración y las relaciones.', 'Las cargas altas, el poco control sobre el trabajo y el maltrato pueden agravarlo.', 'El miedo al señalamiento hace que la gente no pida ayuda.'],
        ['l2460', 'r2764', 'l1090'], ['Divulgar una ruta de atención confidencial (EPS, ARL y líneas de apoyo).', 'Aplicar la batería de riesgo psicosocial y ejecutar su plan de intervención.', 'Entrenar a los jefes para escuchar y orientar, sin indagar diagnósticos.']),
    'congruencia': ('balanza', 'Cuando lo que una persona valora y lo que puede hacer se alejan, puede aumentar la insatisfacción.',
        ['Una brecha sostenida entre trabajo y vida personal se relaciona con agotamiento.', 'Descuidar el autocuidado reduce la capacidad de recuperarse.', 'La insatisfacción puede terminar en ausentismo y retiro.'],
        ['l2191', 'r2646', 'l2460'], ['Respetar la desconexión y los descansos.', 'Preguntar en grupos qué dificulta el equilibrio y acordar cambios.', 'Dar herramientas de manejo del tiempo y del autocuidado.']),
    'diagnosticos': ('lupa', 'Reúne enfermedades comunes y las que podrían relacionarse con el trabajo: el origen se define caso por caso y no con este gráfico.',
        ['Una enfermedad crónica sin control puede llevar a incapacidades más largas.', 'Un diagnóstico frecuente en la población puede tener una causa común en las condiciones de trabajo.', 'Divulgar el diagnóstico de una persona viola su intimidad.'],
        ['l1562e', 'r1843rem', 'r1843res'], ['Pedir a la IPS que confirme, sin nombres, que se hicieron las remisiones.', 'Dirigir las campañas del año a los primeros de la lista.', 'Facilitar a la IPS y a la ARL la información de los puestos cuando estudien el origen de un caso.']),
    'sve': ('escudo', 'Agrupa los hallazgos por sistema del cuerpo para decidir qué programas de vigilancia necesita la empresa.',
        ['Sin un programa, los casos se atienden uno a uno y la causa sigue presente.', 'La falta de seguimiento permite que un hallazgo leve progrese.', 'No contar con vigilancia frente a un riesgo prioritario es un incumplimiento.'],
        ['r1843vig', 'd1072vig', 'r0312pyp'], ['Crear o ajustar el programa de vigilancia de los primeros sistemas de la lista.', 'Definir en cada programa población, metas, responsable e indicadores.', 'Revisar los resultados cada año con el médico y el COPASST o el vigía.']),
    'porVigilar': ('escudo', 'Muestra a quiénes conviene dirigir la prevención, antes de que haya un diagnóstico.',
        ['Un síntoma sin atención puede convertirse en enfermedad.', 'Los hábitos y los síntomas se suman a la exposición del cargo.', 'Una prevención general, sin foco, llega a quien menos la necesita.'],
        ['r1843dx', 'r0312pyp', 'r1843vig'], ['Usar este orden para armar el cronograma de promoción y prevención.', 'Invitar de forma voluntaria a las actividades de cada sistema.', 'Comparar esta cifra con la del siguiente período.']),
}
_ALIAS = {'colesterol_total': 'laboratorio', 'colesterol_ldl': 'laboratorio', 'trigliceridos': 'laboratorio', 'glicemia_pre': 'laboratorio',
          'ansiedad': 'psico', 'depresion': 'psico', 'scl90': 'psico'}
_AGRUPADA = re.compile(r'^(Otr[oa]s? |Sin alteración$|Con alteración \(agrupado\)$)')

# Para el dibujo de diez personas: qué filas suma, cómo se dice y sobre quiénes
_EVALUADOS, _RESPONDIERON, _RESULTADO = 'de los evaluados', 'de quienes respondieron', 'de quienes tienen resultado'
_SUMAS = {
    'edad': (('41 a 50 años', 'Mayor de 50 años'), 'tiene más de 40 años', _EVALUADOS),
    'estadoCivil': (('Unión libre', 'Casado(a)'), 'está casado o vive en unión libre', _EVALUADOS),
    'nivelEducativo': (('Universitario', 'Postgrado'), 'tiene estudios universitarios o de postgrado', _EVALUADOS),
    'hijos': (('1 hijo', '2 hijos', '3 o más hijos'), 'tiene hijos', _EVALUADOS),
    'estrato': (('Estrato 1', 'Estrato 2', 'Estrato 3'), 'vive en estrato 1, 2 o 3', _EVALUADOS),
    'hogar': (('4 a 5 personas', '6 personas o más'), 'vive en hogares de cuatro o más personas', _EVALUADOS),
    'conceptos': (('Apto con recomendaciones o restricciones',), 'tiene recomendaciones o restricciones por atender', _EVALUADOS),
    'ejercicio': (('Nunca', 'Ocasionalmente'), 'hace ejercicio solo de vez en cuando o nunca', _RESPONDIERON),
    'licor': (('1 día a la semana', '2 o más días a la semana'), 'consume licor todas las semanas', _RESPONDIERON),
    'audiometria': (('Disminución leve', 'Disminución moderada o mayor'), 'tiene una disminución de la audición en el tamizaje', _RESULTADO),
    'agudos': (('Más de 25 dB en algún oído',), 'supera 25 dB en las frecuencias agudas de algún oído', _RESULTADO),
    'visual': (('Alteración sin corregir o que requiere revisión',), 'requiere corrección o revisión visual', _RESULTADO),
    'voz': (('Con hallazgos',), 'tiene hallazgos en la evaluación de la voz', _RESULTADO),
    'imc': (('Sobrepeso', 'Obesidad'), 'tiene sobrepeso u obesidad', _RESULTADO),
    'ansiedad': (('Puntaje alto',), 'obtuvo un puntaje alto', _RESULTADO), 'depresion': (('Puntaje alto',), 'obtuvo un puntaje alto', _RESULTADO),
    **{k: (('Fuera del rango esperado',), 'está fuera del rango esperado', _RESULTADO) for k in ('colesterol_total', 'colesterol_ldl', 'trigliceridos', 'glicemia_pre')},
}
# Los que no suman 100 %: cómo se dice que una persona está en la fila, y sobre quiénes
_VARIAS = {
    'antecedentes': ('señala', _RESPONDIERON), 'exposicion': ('señala', _RESPONDIERON), 'sintomas': ('refiere', _RESPONDIERON), 'condiciones': ('refiere', _RESPONDIERON),
    'familiares': ('tiene familiares con', _RESPONDIERON), 'scl90': ('obtuvo un puntaje alto en', _RESULTADO), 'diagnosticos': ('tiene registrado', _EVALUADOS),
    'sve': ('tiene hallazgos del grupo', _EVALUADOS), 'porVigilar': ('refiere síntomas, antecedentes o hábitos del grupo', _RESPONDIERON), 'congruencia': ('tiene congruencia alta en', _RESULTADO),
}
_FORMA = {'genero': 'es de sexo', 'ciudad': 'vive en', 'profesion': 'declara como oficio'}


def _y(partes):
    if len(partes) == 1:
        return partes[0]
    union = 'e' if re.match(r'h?i(?![aeo])|hi$', partes[-1].lower()) else 'y'
    return f"{', '.join(partes[:-1])} {union} {partes[-1]}"


def _el(valor):
    """«El 12,3 %» o «Menos del 0,1 %», para empezar una frase."""
    return f'El {fmt(valor)}' if valor >= 0.1 else 'Menos del 0,1 %'


# Las filas que son un verbo no caben en «refiere …»
_EN_FRASE = {'Fuma': 'tabaquismo', 'Toma medicamentos': 'uso de medicamentos', 'Usa anteojos': 'uso de anteojos', 'Usa lentes de contacto': 'uso de lentes de contacto'}


def _nombre(f):
    nombre = f.get('corto') or f['nombre']
    return _EN_FRASE.get(nombre) or re.sub(r'^\d+\. | \(fuera del mapa\)$', '', nombre)


def _agrupadas(filas):
    return any(_AGRUPADA.match(f['nombre']) or f['porcentaje'] is None for f in filas)


def suma(filas, nombres):
    """Suma de filas publicadas, o None si alguna pudo quedar unida en «Otras…» (el total sería menor que el real) o si son todos:
    decirlo sería afirmar algo de cada persona."""
    total = sum(f['porcentaje'] or 0 for f in filas if f['nombre'] in nombres)
    return None if _agrupadas(filas) or total > 99.94 else total or None


def _lectura_cargos(tipo, r):
    """Compara solo los cargos grandes y solo si todos tienen cifra: el que falta podría ser justamente el más alto."""
    cargos, frases = [c for c in r['por_cargo'] if c['comparable']], []
    for k, nombre in _POR_CARGO[tipo][1]:
        valores = [((c['riesgos'] if tipo == 'riesgosCargo' else c).get(k), c['cargo']) for c in cargos]
        if len(valores) < 2 or any(v is None for v, _ in valores):
            continue
        (alto, cargo), bajo = max(valores), min(valores)[0]
        if alto - bajo >= 5:
            frases.append(f'{nombre[0].lower() + nombre[1:]}, en «{cargo}» ({fmt(alto)})')
    return f"Entre los cargos con más personas, las cifras más altas son: {'; '.join(frases[:4])}." if frases else ''


def leer(tipo, filas, r):
    """(lectura, porcentaje para el dibujo, qué significa)."""
    if tipo in _POR_CARGO:
        return _lectura_cargos(tipo, r), None, ''
    visibles = sorted((f for f in filas if f['porcentaje'] and not f.get('sinDato') and not _AGRUPADA.match(f['nombre'])), key=lambda f: -f['porcentaje'])
    if not visibles:
        return '', None, ''
    if tipo == 'evaluaciones':
        texto = f"Lo que más se hizo fue {_y([f['nombre'].lower() + ' (' + fmt(f['porcentaje']) + ' de los exámenes)' for f in visibles[:2]])}."
        baja = min(filas, key=lambda f: f['asistencia'])  # también «Otros exámenes» y los que nadie se hizo
        if len(filas) > 1 and baja['asistencia'] < 100:
            texto += f" La asistencia más baja es la de {baja['nombre'].lower()}: {fmt(baja['asistencia'])} de los citados."
        return texto, None, ''
    cifras = [f"{_nombre(f)} ({fmt(f['porcentaje'])})" for f in visibles]
    if tipo in _VARIAS:
        verbo, base = _VARIAS[tipo]
        reservadas = any(f['porcentaje'] is None for f in filas)
        if tipo == 'congruencia':
            baja = visibles[-1]
            return (f"{'Entre las áreas con cifra publicable, la' if reservadas else 'La'} de menor congruencia es {_nombre(baja).lower()}: "
                    f"la tiene alta el {fmt(baja['porcentaje'])}."), baja['porcentaje'], f'{base} {verbo} {_nombre(baja).lower()}'
        if tipo == 'condiciones':  # usar anteojos casi siempre encabeza y no es lo que más importa
            visibles = [f for f in visibles if not f['nombre'].startswith('Usa ')] or visibles
            cifras = [f"{_nombre(f).lower()} ({fmt(f['porcentaje'])})" for f in visibles]
        texto = ((f"Entre lo que tiene cifra publicable está{'n' if len(cifras) > 1 else ''} ") if reservadas or tipo == 'condiciones' else 'Lo más frecuente es ') + _y([c[0].lower() + c[1:] if tipo != 'diagnosticos' else c for c in cifras[:3]]) + '.'
        if tipo == 'scl90':
            pasan = [_nombre(f).lower() for f in visibles if f['porcentaje'] > SCL90_ESPERADO]
            texto += f" Se espera hasta un {SCL90_ESPERADO} % en cualquier población" + (f", y lo supera{'n' if len(pasan) > 1 else ''} {_y(pasan)}." if pasan else '.')
            return texto, None, ''  # destacar una sola dimensión se leería como un diagnóstico
        primero = visibles[0]
        return texto, primero['porcentaje'], f"{base} {verbo} {_nombre(primero) if tipo == 'diagnosticos' else _nombre(primero).lower()}"
    if tipo == 'genero':
        frases = [f"{_el(f['porcentaje'])} son {'mujeres' if f['nombre'] == 'Femenino' else 'hombres'}" for f in visibles]
        texto = f"{frases[0]}{f' y {frases[1][0].lower() + frases[1][1:]}' if len(frases) > 1 else ''}."
    elif tipo == 'conceptos' and len(cifras) == 1:
        texto = f'El concepto más frecuente es {cifras[0][0].lower() + cifras[0][1:]}.'
    elif tipo == 'conceptos':
        texto = f'Los conceptos más frecuentes son {_y([c[0].lower() + c[1:] for c in cifras[:2]])}.'
    else:
        texto = (f'Los grupos más numerosos son {_y(cifras[:2])}.' if len(cifras) > 1 else f'El grupo más numeroso es {cifras[0]}.')
    if tipo in ('ejercicio', 'licor'):
        texto = f'Lo que más respondieron fue {_y([c[0].lower() + c[1:] for c in cifras[:2]])}.'
    if tipo in _SUMAS:
        nombres, frase, base = _SUMAS[tipo]
        valor = suma(filas, nombres)
        prueba = base == _RESULTADO
        if valor is None and base == _EVALUADOS and _agrupadas(filas):  # no es un dato de salud reservado: sirve el mínimo
            valor = sum(f['porcentaje'] for f in filas if f['nombre'] in nombres) or None
            base = f'{base}, como mínimo,'
        if valor is None:
            texto, valor, frase = ('', None, '') if prueba else (texto, None, '')
        else:
            dicho = f'{_el(valor)} {base} {frase}.'
            texto = dicho if prueba else f'{texto} {dicho}'
    else:
        base = f"de los ubicados en {tipo_ciudad(tipo, r)}" if tipo.startswith('mapa') else _EVALUADOS
        valor, frase = visibles[0]['porcentaje'], f"{_FORMA.get(tipo, 'vive en')} {_nombre(visibles[0]).lower() if tipo in ('genero', 'profesion') else _nombre(visibles[0])}"
    falta = sum(f['porcentaje'] for f in filas if f.get('sinDato') and f['nombre'] in ('No reporta', 'Otro o no reporta'))
    if falta >= 10 and tipo != 'genero':  # en sexo esa fila también cuenta a quien respondió «Otro»
        texto += f' No hay dato del {fmt(falta)} de los evaluados, así que las demás cifras pueden ser mayores.'
    if falta >= 20:  # con tantos sin dato, destacar una cifra engaña
        valor = None
    return texto.strip(), valor, f'{base} {frase}' if valor else ''


def tipo_ciudad(tipo, r):
    return next(m['ciudad'] for m in r['mapas'] if f"mapa{m['id']}" == tipo)


def fichas(distribuciones, r):
    """{tipo: análisis} de cada gráfico que imprime el PDF."""
    if not r['detalle']:
        return {}
    d = distribuciones
    filas = {'evaluaciones': r['evaluaciones'], 'conceptos': r['conceptos'], 'genero': d['genero'], 'edad': d['edad'], 'estadoCivil': d['estadoCivil'], 'nivelEducativo': d['nivelEducativo'],
             'hijos': d['hijos'], 'ciudad': d['ciudadResidencia'], 'profesion': d['profesionUOficio'],
             **{k: r[k] for k in ('estrato', 'hogar', 'antecedentes', 'exposicion', 'sintomas', 'condiciones', 'familiares', 'diagnosticos', 'sve')}, 'porVigilar': r['por_vigilar'],
             **{f"mapa{m['id']}": m['filas'] for m in r['mapas']}, **{p['id']: p['filas'] for p in r['habitos'] + r['pruebas'] + r['psicologicas']}, **{t: [] for t in _POR_CARGO}}
    salida = {}
    for tipo, f in filas.items():
        dibujo, contexto, riesgos, normas, acciones = _F['mapa' if tipo.startswith('mapa') else _ALIAS.get(tipo, tipo)]
        lectura, valor, frase = leer(tipo, f, r)
        salida[tipo] = {'escena': escena(dibujo), 'lectura': lectura, 'contexto': contexto, 'riesgos': riesgos, 'normas': [NORMAS[n] for n in normas], 'acciones': acciones,
                        'valor': valor, 'frase': frase, 'diez': de_cada_diez(valor) if valor else ''}
    return salida


def ejes(r):
    """Literal g): los mismos datos publicados, reunidos por tema. Solo se ponen uno al lado del otro: no se cruzan personas."""
    if not r['detalle']:
        return []

    def fila(lista, *nombres):
        return next((f['porcentaje'] for f in lista if (f.get('corto') or f['nombre']) in nombres and f['porcentaje']), None)
    pruebas = {p['id']: p['filas'] for p in r['habitos'] + r['pruebas'] + r['psicologicas']}
    de = lambda tipo: suma(pruebas.get(tipo, []), _SUMAS[tipo][0])
    sve = lambda n: fila(r['sve'], n)
    temas = [
        ('Osteomuscular', 'espalda', 'La exposición, los síntomas y el peso actúan sobre el mismo sistema. Conviene una sola intervención: ajustar los puestos, dirigir las pausas activas y acompañar el control de peso.',
         [('señala riesgo biomecánico', fila(r['exposicion'], 'Biomecánico')), ('refiere dolor de espalda', fila(r['sintomas'], 'Dolor de espalda')),
          ('refiere hormigueos', fila(r['sintomas'], 'Hormigueos musculares')), ('tiene hallazgos osteomusculares', sve('Osteomuscular')), ('tiene sobrepeso u obesidad', de('imc'))]),
        ('Salud mental y descanso', 'mente', 'El sueño, el dolor de cabeza y el malestar emocional suelen ir juntos y pueden responder a la carga, los turnos o situaciones personales. La batería de riesgo psicosocial permite saber qué intervenir.',
         [('señala riesgo psicosocial', fila(r['exposicion'], 'Psicosocial')), ('refiere problemas de sueño', fila(r['sintomas'], 'Problemas de sueño')), ('refiere dolor de cabeza frecuente', fila(r['sintomas'], 'Dolor de cabeza frecuente')),
          ('obtuvo puntaje alto en ansiedad', de('ansiedad')), ('obtuvo puntaje alto en depresión', de('depresion'))]),
        ('Corazón y metabolismo', 'corazon', 'Son factores que se suman entre sí y casi todos se pueden cambiar. Un programa de hábitos saludables ayuda con varios al tiempo; la presión, la glicemia y el colesterol necesitan además control médico.',
         [('tiene sobrepeso u obesidad', de('imc')), ('hace poco ejercicio', de('ejercicio')), ('fuma', fila(r['condiciones'], 'Fuma')), ('refiere presión alta', fila(r['condiciones'], 'Presión arterial alta')),
          ('tiene familiares con hipertensión', fila(r['familiares'], 'Hipertensión')), ('tiene colesterol fuera de rango', de('colesterol_total')), ('tiene glicemia fuera de rango', de('glicemia_pre'))]),
        ('Audición', 'oido', 'La molestia que refiere el trabajador y lo que muestra la audiometría deben leerse junto con la medición de ruido del puesto. Sin esa medición no se puede hablar de causa.',
         [('refiere molestia por ruido', fila(r['sintomas'], 'Molestia o jaqueca por ruido')), ('tiene disminución auditiva', de('audiometria')), ('tiene elevadas las frecuencias agudas', de('agudos'))]),
        ('Visión', 'ojo', 'La necesidad de corrección, el dolor de cabeza y la iluminación del puesto se relacionan. Conviene revisar a la vez la corrección visual y la luz del puesto.',
         [('requiere corrección o revisión visual', de('visual')), ('usa anteojos', fila(r['condiciones'], 'Usa anteojos')), ('refiere dolor de cabeza frecuente', fila(r['sintomas'], 'Dolor de cabeza frecuente'))]),
    ]
    salida = [{'titulo': t, 'escena': escena(e), 'texto': x, 'datos': [{'frase': f, 'porcentaje': v} for f, v in datos if v]} for t, e, x, datos in temas]
    return [t for t in salida if len(t['datos']) > 1 and max(d['porcentaje'] for d in t['datos']) >= PREVALENCIA_RELEVANTE]
