# Cidade Murada de Inverno — mapa de game (Blender)

Pequeno mapa medieval em clima frio, gerado 100% por código no Blender (sem texturas externas).

| Arquivo | O que é |
|---|---|
| `panorama.png` | Vista aérea em perspectiva (1920×1080) |
| `vista_rua.png` | Vista ao nível da rua principal, olhando para o castelo |
| `mapa_topo.png` | Mapa de cima (ortográfico) com rótulos, escala e norte |
| `mapa_topo_limpo.png` | O mesmo mapa sem anotações |
| `cidade_medieval_inverno.blend` | Cena completa, com câmeras, luz e materiais |
| `cidade_medieval_inverno.glb` | Geometria para Unity / Unreal / Godot (ver limitações) |
| `gerar_mapa.py` | Gerador procedural da cena |
| `pos_processar.py` | Redução de ruído e anotações do mapa |

## Conteúdo do mapa (~250 × 250 m de área jogável, terreno de 500 × 500 m)

- Muralha com 13 torres redondas e 3 portões (sul, leste e oeste), com ameias e tochas
- Castelo num morro ao norte: muralha própria, 4 torres, portão, torre de menagem e salão
- Igreja com torre sineira e abside
- Praça do mercado calçada, com poço, bancas e braseiros
- Cerca de 50 casas de enxaimel, reboco ou pedra, com janelas acesas, chaminés, barris e caixotes
- Rio congelado a leste, com ponte de pedra; fazendas cercadas fora das muralhas
- Cerca de 1000 pinheiros (instâncias), rochas e montanhas ao fundo
- Neve acumulada automaticamente nas superfícies voltadas para cima: telhados, ameias, árvores e rochas

## Como regenerar

```bash
blender -b -P gerar_mapa.py -- --out saida --mode final --shots hero,map,street --save --glb
python pos_processar.py saida .   # requer opencv-python-headless, numpy, pillow
```

`--mode preview` gera versões rápidas em baixa resolução. A seed é fixa, então o resultado é reproduzível.

## Limitações conhecidas

- **Materiais no .glb:** os materiais são procedurais (nós do Cycles) e o glTF não os converte. A geometria e os nomes dos materiais vão no arquivo, mas as cores precisam ser refeitas na engine.
- **Render:** feito só em CPU com Cycles. O Blender do Ubuntu não tem OpenImageDenoise, por isso o ruído foi reduzido depois, com OpenCV.
- **Escala de detalhe:** os modelos funcionam como blockout detalhado ou vista aérea. Em close-up faltam texturas reais e modelagem fina.
- **Contagem de polígonos:** o terreno tem 160 mil faces e não é otimizado para jogo. Antes de usar em tempo real, faça decimate ou LOD.
