```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	preparar(preparar)
	mejorar_prompt(mejorar_prompt)
	generar_referencia(generar_referencia)
	revisar_referencia(revisar_referencia)
	generar_3d(generar_3d)
	revisar_3d(revisar_3d)
	limpiar_blender(limpiar_blender)
	revisar_final(revisar_final)
	finalizar(finalizar)
	__end__([<p>__end__</p>]):::last
	__start__ --> preparar;
	generar_3d --> revisar_3d;
	generar_referencia --> revisar_referencia;
	limpiar_blender --> revisar_final;
	mejorar_prompt --> generar_referencia;
	preparar -.-> generar_referencia;
	preparar -.-> mejorar_prompt;
	preparar -.-> revisar_3d;
	revisar_3d -.-> finalizar;
	revisar_3d -.-> generar_3d;
	revisar_3d -.-> limpiar_blender;
	revisar_final -.-> finalizar;
	revisar_final -.-> generar_3d;
	revisar_final -.-> generar_referencia;
	revisar_referencia -.-> finalizar;
	revisar_referencia -.-> generar_3d;
	revisar_referencia -.-> generar_referencia;
	finalizar --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```
