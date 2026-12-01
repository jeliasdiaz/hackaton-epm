# 01 · El problema

Hackatón Innóvate Grupo EPM 2026 · Reto "Inteligencia energética del hogar".

Es un documento vivo: el martes 1 de diciembre, cuando lleguen los datos, se actualiza. Lo marcado con ⚠️ es un supuesto pendiente de verificar.

## 0. En cinco líneas

1. EPM entrega 18 meses de datos reales de 22 hogares: consumo hora a hora del medidor inteligente, facturas, pagos, cuentas y notificaciones de la app.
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
| 2 | **Salud de pago:** probabilidad de mora, con un modelo supervisado | P(mora) de la próxima factura, por hogar | Regresión logística regularizada sobre facturas (hogar-mes) | Validación temporal y por hogar; le gana a "repite lo del mes anterior"; probabilidades calibradas | Rigor |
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

### Lo que ya sabemos (términos y condiciones §9 y portal)

| Fuente | Resolución | Campos anunciados |
|---|---|---|
| Consumos AMI (medidor inteligente) | horaria | energía activa, reactiva, corriente y voltaje por hogar |
| Facturas y pagos | mensual | valor, conceptos, tarifa, subsidios, estado, fechas de pago y días de mora |
| Cuentas de clientes | — | ⚠️ por ver (¿estrato? ¿municipio? ¿prepago?) |
| Notificaciones de la app | por evento | ⚠️ por ver (¿tipo? ¿fecha?) |
| Portafolio de productos de EPM | — | ⚠️ por ver |

- **Tamaño:** 22 hogares, ~249 mil lecturas horarias y 18 meses, en un .zip con 5 CSV y el portafolio.
- **Cuándo:** se habilita el martes 1 de diciembre a las 8:00 a. m.
- **Regla de uso:** son datos reales anonimizados, solo para la hackatón. No se publican en el repo (portal) ni se ingresan en servicios externos sin aprobación expresa (términos §13). Cómo trabajamos con eso: ver [`CLAUDE.md`](../CLAUDE.md).

### Lista de verificación del martes ⚠️

Es lo primero que se hace con los datos, con `ice.calidad`, que solo imprime metadatos.

- [ ] Formato de cada CSV (largo o ancho) y llaves entre tablas.
- [ ] Unidades: ¿kWh o Wh?, ¿kvarh?, ¿V y A?
- [ ] ¿La energía activa es el consumo de cada hora o una lectura acumulada a la que hay que restarle la anterior?
- [ ] Convención horaria: ¿"20:00" es 20:00–21:00 (inicio) o 19:00–20:00 (fin)? ¿Zona horaria America/Bogota (UTC−5)?
- [ ] Cobertura: 249 mil / 22 ≈ 11.300 h por hogar, frente a ≈ 13.150 h en 18 meses. Eso da ≈ 86 %: ¿hay huecos o historias más cortas?
- [ ] ¿La corriente es el promedio o el máximo de la hora? Si es el máximo, sirve para ver picos cortos como la ducha.
- [ ] ¿Hay energía exportada o activa negativa (paneles solares)?
- [ ] ¿El periodo de la factura es el mes calendario? ¿Los kWh facturados cuadran con la suma horaria del medidor?
- [ ] ¿Qué trae "cuentas": estrato, municipio, tipo de cliente, prepago, uso de la app?
- [ ] ¿Hay hogares prepago? Esos no pueden caer en mora.
- [ ] ¿Cuánta mora hay y en cuántos hogares se concentra?
- [ ] ¿Qué productos trae el portafolio y con qué información (costo, ahorro)?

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
| H3 | En estratos 1 a 3, cada kWh por encima de la subsistencia se paga sin subsidio, así que bajar hasta el umbral vale más en pesos | Tarifa y subsidio de las facturas; hogares por encima del umbral |
| H4 | Mora previa + factura que sube = más expuesto a un alza de tarifa | Modelo de mora con la factura "estresada" en +10, +20 y +30 % |
| H5 | Las notificaciones de la app se asocian a pagos más rápidos o a cambios de consumo | Comparación antes/después dentro de cada hogar. Ojo: si los recordatorios se envían a quien ya va tarde, comparar entre hogares da un resultado sesgado |
| H6 | Cada hogar reacciona distinto al calor, así que El Niño le pega distinto | Pendiente kWh/°C por hogar contra la temperatura diaria |

## 7. Definiciones (provisionales ⚠️)

| Término | Definición operativa |
|---|---|
| ICE | 0 a 100. Alto = hogar eficiente, poco concentrado en la hora pico y al día con sus pagos. Bajo = más oportunidad de mejora |
| Consumo permanente (carga base) | Percentil 10 del consumo horario entre 1 y 5 a. m. de cada ventana de 30 días; se toma la mediana de las ventanas y se expresa en W |
| Hora pico (punta) | 18:00–21:59 ⚠️ confirmar con EPM |
| Mora | Factura con días de mora > 0 ⚠️ confirmar si usan un umbral |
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
- **Reponderar por estrato:** 22 hogares no representan a los clientes de EPM. Se reponderan con la distribución por estrato de EPM ⚠️.
- **No sumar los picos de cada hogar como si fueran simultáneos.** Se usa el consumo de todos en la misma hora pico (coincidencia).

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
| Estrato | Cuentas, o deducido del % de subsidio de las facturas | Describir segmentos, escalar a EPM (reponderar), medir el riesgo tarifario | Bajar el ICE o negar productos a un hogar por ser de estrato bajo |
| Ubicación | Cuentas, si viene y varía | Por su efecto real: la altitud cambia el umbral de subsistencia (130 o 173 kWh ⚠️) y el clima | Como variable "sí/no" en un modelo |
| Temperatura | Histórico público (Open-Meteo) de Medellín o del municipio; solo se envían fechas y coordenadas | Sensibilidad kWh/°C por hogar: cuánto le pega El Niño | — |
| Calendario | Festivos, fines de semana, vacaciones, diciembre y primas de junio y diciembre | Explicar patrones de consumo y de pago | — |
| Notificaciones de la app | CSV del reto | Canal para ejecutar el plan; comparación antes/después en cada hogar | Afirmar que causan el pago si se envían de forma dirigida |

## 10. Riesgos y cómo se tapan

| Riesgo | Por qué duele | Parche |
|---|---|---|
| Solo 22 hogares | Agrupaciones, modelos y comparaciones inestables; dos jurados son científicos de datos | Agrupar ~1.500 semanas-hogar, modelar ~400 facturas, ICE con umbrales fijos |
| El modelo de mora "ve el futuro" | Métricas infladas que se caen en la final | Solo información disponible al emitir cada factura; validación con meses posteriores |
| Representatividad | 22 hogares no son EPM | Reponderar por estrato, dar rangos y escenarios |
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
| Creatividad e innovación | 15 % | Señales de uso, la rutina (perfiles por semana) separada de los eventos (usos), notificaciones como canal, agua del embalse |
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

## Fuentes

- Página pública del reto y portal del participante: <https://hackatoninnovate-grupoepm.vercel.app>
- Términos y condiciones de la Hackatón Innóvate Grupo EPM 2026 (PDF, enlazado desde la página).
- ⚠️ Consumo de subsistencia y subsidios por estrato: valores de referencia de la regulación colombiana, que se verifican con las facturas del reto.
