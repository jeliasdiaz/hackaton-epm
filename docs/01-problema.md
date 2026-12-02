# 01 · El problema

Hackatón Innóvate Grupo EPM 2026 · Reto "Inteligencia energética del hogar".

Es un documento vivo. Se actualizó el martes 1 de diciembre con el diccionario de datos y las primeras corridas con los datos reales. No trae cifras de los datos: esas solo salen en la corrida local del pipeline. Lo marcado con ⚠️ sigue pendiente.

## 0. En cinco líneas

1. EPM entrega 18 meses (abril de 2025 a septiembre de 2026) de datos reales de 22 hogares: consumo hora a hora del medidor inteligente, facturas con el detalle de sus conceptos y pagos, la foto de facturas en mora a la fecha de corte y las cuentas. No trae notificaciones de la app ni estrato.
2. Con eso hay que construir un **Índice de Comportamiento Energético (ICE)** de 0 a 100 por hogar, con subíndices que se entiendan y pesos justificados.
3. Para construirlo se lee **cómo y cuándo** consume cada hogar y **en qué** (señales de uso), y se estima su **probabilidad de mora**.
4. Con el ICE se recomiendan **hasta 3 productos** del portafolio de EPM por hogar, cada uno con la señal que lo origina y su ahorro en kWh y pesos.
5. Al final se suma el aporte de todos ante **El Niño**: MW evitados en la hora pico, GWh ahorrados y clientes en riesgo por alza de tarifa.

## 1. Por qué importa

- Con El Niño llueve menos y bajan los embalses. La mayor parte de la energía de Colombia y de EPM es hidráulica, así que hay que prender más térmicas, que son más caras. Sube el precio de la energía en bolsa y, con él, la presión sobre la tarifa.
- Cada kWh que un hogar no consume es agua que se queda en el embalse. Cada kW que no se consume en la hora pico es capacidad que el sistema no tiene que prender.
- El pico del hogar (7 a 10 p. m., según la curva del portal) coincide con el pico del sistema.
- Un alza de tarifa golpea primero a los hogares que ya pagan con dificultad. Esos son los "clientes en riesgo por alza tarifaria".

## 2. La pregunta central

> ¿En qué y cuándo gasta energía cada hogar, cuánto puede ahorrar (sobre todo en la hora pico), qué le ofrecemos para lograrlo y qué hogares no aguantan un alza de tarifa?

## 3. Las 5 preguntas del reto, aterrizadas

| # | Lo que pide el reto | Qué entregamos | Método | Cómo sabemos que está bien | Suma en |
|---|---|---|---|---|---|
| 1 | **Perfiles de consumo:** patrones, consumo permanente y señales de los principales usos, con un modelo no supervisado | Segmento con nombre por hogar, carga base en W y usos estimados en kWh/mes por categoría | Agrupación de *semanas* de cada hogar (la rutina; no se agrupan hogares), carga base por percentil nocturno y reglas de señales para los eventos | Agrupación estable; usos + residuo = consumo total; detectores probados en datos sintéticos donde se sabe la verdad | Rigor, Creatividad, Correlaciones |
| 2 | **Salud de pago:** probabilidad de mora, con un modelo supervisado | P(mora) de la próxima factura, por hogar | Regresión logística regularizada sobre facturas (hogar-mes) | Validación temporal y por hogar; se compara con una regla simple (repetir el último resultado que se conocía al emitir la factura); probabilidades calibradas | Rigor |
| 3 | **ICE:** 0 a 100 por hogar, con subíndices interpretables y pesos justificados | Tabla con ICE, subíndices y segmento por hogar | Subíndices con umbrales fijos y pesos según el impacto de cada palanca | El orden de los hogares casi no cambia si los pesos se mueven ±20 % | Rigor, Escalabilidad |
| 4 | **Portafolio sugerido:** hasta 3 productos priorizados por hogar, justificados con datos | Ficha por cliente con oportunidades y top 3 en kWh y pesos | Matriz señal → producto, con un puntaje | Cada recomendación cita su señal y su cifra | Creatividad, Impacto, Escalabilidad |
| 5 | **Estrategia ante El Niño:** plan por hogar con cifras y aporte de todos los clientes a EPM | MW evitados en punta, GWh ahorrados y clientes en riesgo | Fórmulas de la sección 8, con escenarios de adopción | Supuestos explícitos; rangos, no una sola cifra | Impacto |

**Entregables (portal):**
- pitch en YouTube de 3 min;
- tabla del ICE;
- ficha por cliente;
- aporte ante El Niño;
- notebook (ETL, variables, modelo y scoring);
- dashboard o reporte.

El link del video se entrega **antes del jueves 3 de diciembre a las 10:00 a. m.**, junto con el link del repo, el nombre de la solución y una descripción.

## 4. Los datos

### Qué llegó (diccionario de datos y `datos-reto.zip`)

| Archivo | Una fila es | Qué trae |
|---|---|---|
| `consumos.csv` | una hora de un hogar | energía activa consumida e inyectada (kWh); reactiva inductiva, capacitiva y en exceso (kVArh); corriente y voltaje por fase |
| `facturas.csv` | una factura | emisión, vencimiento, fecha de pago, estado (Pagada, Pendiente, Cancelada), valor, lista de conceptos (energía, subsidio, contribución, alumbrado, intereses de mora, reactiva, excedentes solares, ajustes) y pagos por la plataforma digital |
| `dias_mora.csv` | una factura vencida y sin pagar al corte (14 de septiembre de 2026) | días de mora a esa fecha. Es una foto, no la historia |
| `fecha_pago.csv` | una factura | puente factura → hogar (a pesar del nombre, no trae fechas) |
| `cuentas.csv` | un hogar | cuenta y tipo de titular (persona natural) |
| `portafolio.csv` (aparte) | un producto | 6 productos: eficiencia energética, solar, solar comunitaria, solar con baterías, EPM a tu puerta y energía prepago |

- **No trae:** notificaciones de la app, estrato, municipio ni prepago.
- **Regla de uso:** son datos reales anonimizados, solo para la hackatón. No se publican en el repo (portal) ni se ingresan en servicios externos sin aprobación expresa (términos §13). Cómo trabajamos con eso: ver [`CLAUDE.md`](../CLAUDE.md).
- **Cómo se leen:** `ice/epm.py` traduce estos archivos al esquema del pipeline. Sus decisiones están escritas en el mismo archivo.

### Lista de verificación (resuelta el martes)

- [x] **Formato y llaves:** formato largo. Todo se une por hogar (`id_service`); `dias_mora.csv` llega a su hogar por `fecha_pago.csv`.
- [x] **Unidades:** kWh, kVArh, voltios y amperios.
- [x] **Energía activa:** es el consumo de cada hora, no una lectura acumulada.
- [x] **Horas:** vienen en hora local. El valle del consumo cae en la madrugada, como en la curva del portal.
- [x] **Cobertura:** hay hogares con historia más corta que el periodo; el reporte de calidad lo mide hogar por hogar.
- [x] **Corriente:** viene por fase y el servicio usa dos fases. Se suma como indicador de carga.
- [x] **Paneles solares:** hay energía inyectada en la muestra.
- [x] **Medidor contra factura:** cuadran. Cada factura cobra el consumo de unos 18 días antes de emitirse, y el mes se asigna en orden dentro de cada hogar.
- [x] **Cuentas:** no traen estrato ni municipio. El estrato se deduce del subsidio y la contribución de las facturas, y en la muestra no varía.
- [x] **Prepago:** no viene.
- [x] **Mora:** es frecuente, y un grupo de hogares acumula atrasos largos. Por eso la definición importa (sección 7).
- [x] **Portafolio:** 6 productos, sin costos ni ahorros de referencia.

Dos sorpresas que el adaptador ya resuelve:
- Cada factura trae su lista de conceptos repetida: las entradas idénticas cuentan una vez.
- Hay facturas "Pendiente" con fecha de pago (abonos parciales): siguen abiertas, y EPM las tiene en mora.

## 5. Lo que ya dice la curva promedio del portal

El portal publica el consumo promedio por hora de "un hogar del reto". Antes de ver los datos, ya dice esto:

| Dato | Valor | De dónde sale |
|---|---|---|
| Consumo diario | 5,06 kWh/día ≈ 154 kWh/mes | suma de las 24 horas |
| Pico | 0,30 kWh a las 8 y 9 p. m. | el máximo |
| Valle | 0,12 kWh a las 4 a. m. | el mínimo |
| Pico / valle | 2,5 | 0,30 / 0,12 |
| Factor de carga | 0,70 | promedio / pico = 0,211 / 0,30 |
| Carga base | ≤ 120 W, es decir ≤ 57 % del consumo | valle × 24 h / total |
| Peso de 6 a 10 p. m. | ≈ 22 % del día en 4 horas | si fuera plano, sería 16,7 % |
| Meseta de 10 a. m. a 2 p. m. | ≈ 0,24 kWh por hora | gente en casa, cocción o planchado (se verifica por hogar) |

Dos advertencias:

- **La carga base de la curva promedio es un techo, no el valor real.** El mínimo del promedio siempre es mayor o igual al promedio de los mínimos de cada hogar. La carga base real se mide hogar por hogar.
- **El hogar promedio estaría ≈ 18 % por encima del consumo de subsistencia.** Consume 154 kWh/mes frente a 130 kWh/mes de subsistencia. ⚠️ Ese umbral es el de municipios a más de 1.000 msnm, como Medellín; se verifica con la tarifa y los subsidios de las facturas.

## 6. Hipótesis

| # | Hipótesis | Cómo la probamos |
|---|---|---|
| H1 | La oportunidad grande es permanente (nevera, aparatos en espera), no solo de hábitos | Carga base por hogar y su peso en el consumo; hogares con base muy por encima de la mediana |
| H2 | Los MW están entre 6 y 10 p. m. | Peso de esas horas por hogar y por segmento |
| H3 | En estratos 1 a 3, cada kWh por encima de la subsistencia se paga sin subsidio, así que bajar hasta el umbral vale más en pesos | Tarifa y subsidio de las facturas; hogares por encima del umbral. Todos los hogares de la muestra reciben subsidio, así que H3 aplica a los 22 |
| H4 | Mora previa + factura que sube = más expuesto a un alza de tarifa | Modelo de mora con la factura "estresada" en +10, +20 y +30 % |
| H5 | Los datos no traen notificaciones. Se cambia por: pagar por la plataforma digital se asocia a menos mora | Variable del modelo de pago, contando solo los pagos digitales anteriores a cada factura. Es asociación, no causa |
| H6 | Cada hogar reacciona distinto al calor, así que El Niño le pega distinto | Pendiente kWh/°C por hogar contra la temperatura diaria |

## 7. Definiciones (provisionales ⚠️)

| Término | Definición operativa |
|---|---|
| ICE | 0 a 100. Alto = hogar eficiente, poco concentrado en la hora pico y al día con sus pagos. Bajo = más oportunidad de mejora |
| Consumo permanente (carga base) | Percentil 10 del consumo horario entre 1 y 5 a. m. de cada ventana de 30 días; se toma la mediana de las ventanas y se expresa en W |
| Hora pico (punta) | 18:00–21:59 ⚠️ confirmar con EPM |
| Mora | Factura con **más de 15 días** de atraso (decidido el 1 de diciembre; se revisa con la respuesta del foro). **Por qué, primero por lo que significa:** pagar unos días tarde es una costumbre común y barata; pasar de 15 días ya es atrasarse de verdad. **Y porque con ella el modelo sirve:** el día de la emisión marca una parte chica de las facturas, y ahí queda buena parte de la mora que de verdad ocurre después. El pipeline lo imprime en meses posteriores y en hogares nuevos: qué parte se marca, qué parte de la mora se atrapa (con su intervalo de 95 %), cuántas veces el azar, qué hace la regla simple marcando las mismas facturas y con cuántos días de anticipación. Las cuatro definiciones (0, 15, 30 y 60 días) se muestran como prueba de robustez, no para escoger la que más favorece |
| Riesgo alto | P(mora) de **25 % o más** (decidido el 1 de diciembre). Con mora de más de 15 días, el modelo separa el cuarto de facturas de más riesgo, y ese cuarto empieza cerca de 25 %. Los porcentajes del modelo se leen como un orden, no como una probabilidad literal: la calibración muestra que los comprime hacia el medio. **Al cliente se le dice "riesgo alto" o "bajo", nunca un porcentaje** |
| Prepago con crédito | Para el riesgo alto: recarga su meta del mes (la mediana de sus meses anteriores), alerta cuando le quedan 3 días de saldo, crédito de energía si se le acaba (nunca menos que su consumo permanente), exceso a tarifa × 1,3 (supuesto nuestro) y premio si el mes siguiente cierra por debajo del 90 % de su meta. La meta y el 90 % son los del programa transitorio de la CREG: mediana de los consumos promedio diarios y ahorro reconocido por debajo del 90 % (Circular CREG 348 de 2026, que desarrolla la Res. 101 120); la CREG no cobra hasta el 110 %, que es donde el semáforo del coach pasa a rojo. **Caso base: no supone que baje el consumo**; el ~13 % medido en Ciudad del Cabo va como escenario |
| Ruta solar (siguiente paso) | Al riesgo alto no se le niega la ruta solar: se le ofrece primero prepago y eficiencia, y cuando lleve 3 meses seguidos con riesgo bajo, pasa al producto solar que le toca |
| Coach hídrico (propuesta) | Capa digital para todos, sin pedirla: semáforo de embalses, comparación con hogares eficientes parecidos y alerta de mitad de mes. Efecto supuesto: 2 % del consumo (Opower) |
| Billetera energética (propuesta) | Para riesgo bajo y estrato medio, si la pide: presupuesto del mes en pesos con alertas al 50, 80 y 100 %. No se le supone ahorro: su valor es que un alza no llegue por sorpresa |
| Plan Renueve (propuesta) | En eficiencia y EPM a tu puerta: cuánto puede costar el cambio de equipos para que lo pague su propio ahorro en 36 cuotas, sin que suba la factura. Lo financia un aliado, o EPM solo lo que sea parte del servicio ⚠️ |
| Factura sin desenlace | Vence después del corte, o sigue abierta sin haber pasado el umbral: todavía no se sabe si cae en mora, y el modelo no la usa para entrenar |
| Mes de consumo de una factura | El de unos 18 días antes de su emisión; luego se asigna en orden dentro de cada hogar |
| Segmento energético | Grupo del hogar según su mezcla de tipos de día, su nivel de consumo y su carga base |
| Uso final estimado | kWh/mes atribuidos a cada categoría del portal: consumo permanente, iluminación, alta potencia y motores (más solar, si aparece) |
| Ahorro | kWh/mes y $/mes; los pesos, al precio marginal (sección 8) |
| MW evitados en punta | Reducción del consumo en la hora pico, sumada sobre los clientes |
| GWh ahorrados | Reducción de energía durante el episodio de El Niño (6 meses ⚠️) |
| Cliente en riesgo por alza tarifaria | Hogar cuya probabilidad de mora, con la factura subida, supera un umbral; o cuya factura nueva supera la más alta que ha pagado a tiempo |

## 8. Fórmulas de impacto

> **kW contra kWh, en simple.** El kW es la potencia: cuánto jala algo en un instante. El kWh es la energía: cuánto jaló durante una hora. Si un hogar consume 0,30 kWh entre las 8 y las 9 p. m., tuvo en promedio 300 W (0,30 kW) prendidos esa hora. Por eso, ahorrar X kWh en la hora pico equivale a X kW evitados en esa hora.

### MW evitados en punta

MW = Σ_s N_s × promedio_{h∈s}(ΔP_h) × a / 1.000

- ΔP_h: kW que el hogar h deja de consumir en la hora pico.
- N_s: clientes de EPM en el grupo s (estrato o segmento). ⚠️ Dato que hay que pedir.
- a: adopción, la fracción de hogares que hace el cambio.

### GWh ahorrados

GWh = Σ_s N_s × promedio_{h∈s}(ΔE_h) × T × a / 1.000.000

- ΔE_h: kWh/mes que ahorra el hogar h.
- T: meses del episodio.

### Reglas para que las cifras aguanten

- Escenarios de adopción de **5, 15 y 30 %**. Nunca una sola cifra.
- **Representatividad:** 22 hogares no representan a los clientes de EPM, y el estrato no varía en la muestra, así que no se puede reponderar por estrato. El aporte se reporta por cada 100.000 hogares parecidos a los de la muestra, y se dice así ⚠️.
- **No sumar los picos de cada hogar como si fueran simultáneos.** Se usa el consumo de todos en la misma hora pico (coincidencia).

### Por capas: de dónde sale cada MW

El ahorro promedio por cliente se arma en capas, y cada una se aplica sobre lo que deja la anterior, así que el mismo kWh no se cuenta dos veces:

1. **Plan por hogar:** a × S. S es el ahorro medido en las señales de cada hogar y a, la adopción.
2. **+ Coach hídrico para todos:** e_c × (C − a × S). C es el consumo promedio por cliente y e_c = 2 % (Opower). No depende de la adopción, porque le llega a todos.
3. **+ Efecto del prepago:** a × e_p × (1 − e_c) × R. R es el consumo que les queda a los hogares de riesgo alto, promediado sobre todos los clientes, y e_p ≈ 13 % (Ciudad del Cabo). Va de último porque es el supuesto más lejano de estos datos.

La cifra conservadora es la primera capa. Las otras dos se muestran aparte, con su fuente.

### Agua que se queda en el embalse

V = E / (ρ · g · H · η)

Con H = 600 m de caída y η = 0,9 de eficiencia, 1 GWh ≈ 680 mil m³ ≈ 270 piscinas olímpicas. ⚠️ H y η se toman de una central de EPM de referencia.

### Ahorro en pesos

$ = ΔE × precio marginal ⚠️ (todo se verifica con la tarifa y los subsidios de las facturas)

- **Estratos 1 a 3, por encima del consumo de subsistencia:** el kWh extra se paga sin subsidio.
- **Estratos 1 a 3, por debajo:** el kWh lleva subsidio (referencia: estrato 1 ~60 %, estrato 2 ~50 %, estrato 3 ~15 %).
- **Estrato 4:** tarifa plena.
- **Estratos 5 y 6:** tarifa plena + contribución del 20 %.

### Clientes en riesgo por alza tarifaria

Escenarios de alza de 10, 20 y 30 % ⚠️ (o el que dé EPM). Un hogar está en riesgo si:
- su P(mora), con la factura × (1 + alza), supera un umbral; o
- su factura nueva supera la más alta que ha pagado a tiempo.

## 9. Variables cualitativas y de contexto

**Postura: lo social protege, no castiga.**

Con 22 hogares, meter estrato o zona como variables de un modelo produce "efectos" basados en 3 o 4 hogares por categoría: ruido que parece hallazgo. Por eso se usan para otras cosas:

| Variable | De dónde sale | Para qué sí | Para qué no |
|---|---|---|---|
| Estrato | Deducido del subsidio y la contribución de las facturas (las cuentas no lo traen). En la muestra no varía | Calcular el precio marginal del kWh (subsidio hasta la subsistencia) | Segmentar o reponderar (no hay variación); bajar el ICE o negar productos por estrato |
| Ubicación | No viene en los datos | Se asume el umbral de subsistencia de Medellín (130 kWh) ⚠️ | — |
| Temperatura | Histórico público (Open-Meteo) de Medellín o del municipio; solo se envían fechas y coordenadas | Sensibilidad kWh/°C por hogar: cuánto le pega El Niño | — |
| Calendario | Festivos, fines de semana, vacaciones, diciembre y primas de junio y diciembre | Explicar patrones de consumo y de pago | — |
| Pago por la plataforma digital | `facturas.csv` (no hay notificaciones) | Canal para ejecutar el plan; variable del modelo de pago, solo con pagos anteriores a cada factura | Afirmar que pagar por la app causa pagar a tiempo |

## 10. Riesgos y cómo se tapan

| Riesgo | Por qué duele | Parche |
|---|---|---|
| Solo 22 hogares | Agrupaciones, modelos y comparaciones inestables; dos jurados son científicos de datos | Agrupar ~1.500 semanas-hogar, modelar ~400 facturas, ICE con umbrales fijos |
| El modelo de mora "ve el futuro" | Métricas infladas que se caen en la final | Cada factura solo usa lo que se sabía al emitirla: los días de atraso de las anteriores se cuentan hasta esa fecha, y una abierta que no ha pasado el umbral no cuenta. Hay una prueba automática que lo verifica |
| Definición de mora | Con cualquier atraso, casi todos los hogares están "en mora" y el modelo mide costumbre, no riesgo. Si se escoge la definición donde el modelo sale mejor, parece hecho a la medida | Más de 15 días, justificado primero por lo que significa; las cuatro definiciones se muestran como robustez; se pregunta en el foro |
| Efectos traídos de otros países | El 13 % del prepago es de Ciudad del Cabo (cambio obligatorio) y el 2 % del coach, de Estados Unidos | Caso base sin esos efectos; van como capas aparte, con su fuente, y se dice que son supuestos |
| Financiar equipos en la factura | El Consejo de Estado tumbó el programa Somos de EPM: financiar electrodomésticos se sale de su objeto | El Plan Renueve calcula cuánto paga el ahorro, no propone un crédito de EPM: lo financia un aliado, o EPM solo lo que es parte del servicio (como la conexión a gas) ⚠️ |
| Citar la CREG 101 120 de 2026 | Su arranque se suspendió (Circular 326) y se movió (Res. 101 126); no es de prepago | Se cita como inspiración ("como el programa transitorio de la CREG"), y antes del video se verifica si está en operación |
| Perfiles inestables | Los hogares tienen casi la misma forma de día: los grupos cambian con otra muestra | No apoyar el pitch en ellos; ⚠️ propuesta: segmentar por nivel, carga base y tendencia |
| Representatividad | 22 hogares no son EPM, y el estrato no varía en la muestra | Escenarios y rangos, decir para qué tipo de hogar valen las cifras |
| Datos por hora para señales de uso | Una ducha de 10 minutos se diluye en la hora | Hablar de "señales", no de aparatos; probar en sintéticos; usar la corriente si es máxima |
| Cifras infladas | Un jurado con 17 años en centrales las desarma | Fórmulas explícitas, coincidencia, escenarios y horizonte de tiempo |
| Regla de IA y datos | Descalificación (términos §8 y §13) | Trabajo "en ciego" (ver `CLAUDE.md`) |
| Tiempo | El video decide el corte y suele quedar de último | Guion el miércoles en la tarde; entrega el jueves a las 9:15 |

## 11. Reglas que nos afectan

- **IA permitida si se declara** (§13). → Sección "Uso de IA" del README.
- **No ingresar datos de EPM en servicios externos sin aprobación expresa** (§13). → Trabajo en ciego.
- **No publicar los datos en el repo** (portal). → `.gitignore`.
- **Plagio o material ajeno sin citar = descalificación** (§13). → Citar librerías y fuentes.
- **Los derechos patrimoniales de lo que se haga se ceden a EPM** (§15). → No meter código de otros proyectos.
- **Hay que poder explicar y defender técnicamente la solución** (§13). → Los dos entienden todo.
- **Equipos de máximo 2 personas** (§5).

## 12. Cómo sumamos en la rúbrica

Los 10 finalistas se califican de 1 a 5 (en pasos de 0,5) en cada criterio. El primer corte sale del video.

| Criterio | Peso | Qué mostramos |
|---|---|---|
| Rigor técnico | 25 % | Limpieza documentada; validación con meses posteriores y por hogar; comparación contra una regla simple; usos coherentes con el total; todo reproducible con sintéticos |
| Impacto ante El Niño | 20 % | MW, GWh, m³ de agua y clientes en riesgo, por escenario y con supuestos |
| Creatividad e innovación | 15 % | Una sola mecánica (meta, alerta y premio) en tres intensidades: coach hídrico para todos, billetera para quien pide control y prepago con crédito para el riesgo alto. Ruta solar como graduación, Plan Renueve, señales de uso y agua del embalse |
| Correlaciones y visualizaciones | 15 % | Consumo por hora y temporada, temperatura, segmentos; gráficos que se entienden solos |
| Escalabilidad y aplicabilidad | 15 % | ICE con umbrales fijos, proceso que corre para miles de hogares, canal = app de EPM |
| Presentación | 10 % | Pitch de 3 min con una historia, la ficha de un hogar y cifras que se recuerdan |

## 13. Lo que no haremos

- **Deep learning:** con 22 hogares no se justifica ni se defiende.
- **Identificar aparatos o marcas:** los datos por hora dan categorías de uso, no aparatos.
- **ICE comparando contra los otros 21:** cambiaría cada vez que entra un hogar nuevo.
- **Una sola cifra de impacto sin escenarios.**
- **Publicar el dashboard en internet con datos reales.**
- **Usar el estrato para castigar.**

## 14. Piloto para comprobar el ahorro

El foro lo dijo: un piloto con grupo de control es un buen complemento para mostrar cómo se comprobaría el ahorro estimado. Con 22 hogares, el modelo de mora es débil con hogares que no ha visto, y los efectos del coach (2 %, Opower) y del prepago (~13 %, Ciudad del Cabo) vienen de otros países. El piloto los mide aquí.

| | Coach hídrico | Prepago con crédito |
|---|---|---|
| **Quiénes** | Hogares con medidor inteligente | Hogares de riesgo alto que aceptan el prepago |
| **Cómo se reparten** | Sorteo en dos grupos del mismo tamaño: uno recibe el coach y el otro no. Le llega a todos sin pedirlo, como los reportes de Opower; el que quiera se sale | Sorteo entre los que aceptan: unos empiezan ya, los otros 3 meses después (el grupo de control también lo recibe) |
| **Cuánto dura** | 3 meses, contra sus 3 meses anteriores | 3 meses |
| **Qué se mide** | kWh/mes, kWh en la hora pico y meses sobre el 110 % de la meta. Diferencia en diferencias: lo que cambia para todos (clima, tarifa, El Niño) se cancela | Parte de facturas con más de 15 días de atraso, días sin saldo y crédito usado |
| **Cuántos hogares** | Los calcula `ice/piloto.py` con la variación trimestral de los propios hogares: para ver un 2 % y para ver un 5 % | Con la mora de los hogares de riesgo alto, para ver que baja a la mitad ⚠️ |
| **Cuánto cuesta** | Casi nada: mensajes por la app y con la factura | Medidores con función prepago (Resolución MinEnergía 40386 de 2026, por revisar) |

**Cómo se lee el resultado:**
- **El coach funciona** si el grupo con coach baja más que el de control, con un intervalo de 95 % que no cruce cero.
- **La alerta se comprueba de una vez:** sus aciertos se miden en vivo, no con datos históricos.
- **El prepago funciona** si baja la mora sin que suban los días sin saldo.

**Cuidados:**
- A nadie se le corta la luz por estar en el piloto: el crédito cubre lo esencial.
- Los datos se tratan como hoy, sin salir de EPM.
- El grupo de control no pierde nada que tenga hoy.

## Fuentes

- Página pública del reto y portal del participante: <https://hackatoninnovate-grupoepm.vercel.app>
- Términos y condiciones de la Hackatón Innóvate Grupo EPM 2026 (PDF, enlazado desde la página).
- ⚠️ Consumo de subsistencia y subsidios por estrato: valores de referencia de la regulación colombiana, que se verifican con las facturas del reto.
- Prepago: B. K. Jack y G. Smith, "Charging Ahead: Prepaid Metering, Electricity Use, and Utility Revenue", *American Economic Journal: Applied Economics* (2020); NBER w22895 (2016).
- Reportes de consumo con comparación social: H. Allcott, "Social Norms and Energy Conservation", *Journal of Public Economics* 95 (2011).
- Programa transitorio de incentivos al uso eficiente de la energía: Resolución CREG 101 120 de 2026, Circular CREG 326 de 2026 y Resolución CREG 101 126 de 2026 (gestor normativo de la CREG).
- Fin del programa Somos de EPM por decisión del Consejo de Estado (prensa, mayo de 2023).
- Antecedente local de ahorro ante El Niño: campaña "Apagar paga" (marzo y abril de 2016; cifras de prensa, sin auditoría independiente).
