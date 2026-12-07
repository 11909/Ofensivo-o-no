# Celda para Colab: fusiona etiquetas_claude.csv en comentarios_redes.csv de Drive.
# Antes: sube etiquetas_claude.csv a la carpeta de Drive "ML /ofensivo_no_ofensivo" (reemplaza la anterior;
# la nueva trae las 991 de antes + 1,023 de los textos de CO/UY/PE).
# Nunca toca filas manuales. Con SOBRESCRIBIR_MODELOS=True también reemplaza lo que pusieron
# pysentimiento, el consenso o el aprendizaje activo (modelo:*), porque la etiqueta de Claude es revisada a mano.
import os, shutil, pandas as pd
from datetime import datetime
SOBRESCRIBIR_MODELOS = True
CARPETA = next(p for p in ['/content/drive/MyDrive/ML /ofensivo_no_ofensivo',
                           '/content/drive/MyDrive/ML/ofensivo_no_ofensivo'] if os.path.isdir(p))
csv = f'{CARPETA}/comentarios_redes.csv'
shutil.copy(csv, f'{CARPETA}/comentarios_redes_respaldo_{datetime.now():%Y%m%d-%H%M}.csv')
df = pd.read_csv(csv, dtype=str, keep_default_na=False)
et = pd.read_csv(f'{CARPETA}/etiquetas_claude.csv', dtype=str, keep_default_na=False).set_index('id')
origen = df['origen_clase'].fillna('')
libre = (df['clase'].str.strip() == '') & (origen != 'manual')
if SOBRESCRIBIR_MODELOS:
    libre |= origen.str.startswith('modelo:') & (origen != 'modelo:claude')
libre &= df['id'].isin(et.index)
for col in ['clase', 'etiqueta', 'origen_clase']:
    df.loc[libre, col] = df.loc[libre, 'id'].map(et[col])
df.to_csv(csv, index=False, encoding='utf-8')
no_encontradas = (~et.index.isin(df['id'])).sum()
print(f'Fusionadas {libre.sum()} de {len(et)} etiquetas ({no_encontradas} ids no están en el CSV). '
      f'Pendientes que quedan: {(df.clase.str.strip()=="").sum()}')
# Para quitarlas después: filas con origen_clase == 'modelo:claude' -> vaciar clase, etiqueta y origen_clase.
