# Análise de poder pré-registrada (ADR-0009)

α = 0.05, poder alvo = 0.8, McNemar exato bicaudal; dados-piloto = S3-Top vs 4b, SEED 42+43 (60 pares). Fração de trials network-delay no piloto: 0.33.

## Contagens pareadas do piloto
```
      stratum  n  acc_4b  acc_top  b  c  concord  mcnemar_exact_p
       global 60  0.8167     0.75 10  6       44           0.4545
   cpu-stress 21  0.9524     1.00  0  1       20           1.0000
     pod-kill 19  1.0000     1.00  0  0       19              NaN
network-delay 20  0.5000     0.25 10  5        5           0.3018
```

## N requerido (pares no estrato e trials totais do desenho fatorial)
```
      stratum    scenario    p_b    p_c  n_pairs_required_in_stratum  n_trials_total_required
       global      piloto 0.1667 0.1000                        493.0                    493.0
       global conservador 0.1141 0.1608                          NaN                      NaN
       global    otimista 0.2370 0.0605                         79.0                     79.0
   cpu-stress      piloto 0.0000 0.0476                          NaN                      NaN
   cpu-stress conservador 0.0000 0.1465                          NaN                      NaN
   cpu-stress    otimista 0.0725 0.0144                        210.0                    600.0
     pod-kill      piloto 0.0000 0.0000                          NaN                      NaN
     pod-kill conservador 0.0000 0.0796                          NaN                      NaN
     pod-kill    otimista 0.0796 0.0000                         98.0                    310.0
network-delay      piloto 0.5000 0.2500                         99.0                    297.0
network-delay conservador 0.3623 0.3898                          NaN                      NaN
network-delay    otimista 0.6377 0.1482                         27.0                     81.0
```

## Assurance (poder esperado sob incerteza do piloto)
```
      stratum  n_trials_total  assurance_mean   p10   p90
       global              60           0.192 0.032 0.436
       global             120           0.341 0.042 0.787
       global             240           0.517 0.062 0.982
       global             360           0.608 0.078 0.999
   cpu-stress              60           0.021 0.000 0.050
   cpu-stress             120           0.114 0.000 0.387
   cpu-stress             240           0.295 0.004 0.922
   cpu-stress             360           0.409 0.016 0.994
     pod-kill              60           0.006 0.000 0.003
     pod-kill             120           0.032 0.000 0.063
     pod-kill             240           0.118 0.000 0.445
     pod-kill             360           0.200 0.000 0.781
network-delay              60           0.245 0.033 0.583
network-delay             120           0.418 0.040 0.900
network-delay             240           0.601 0.058 0.998
network-delay             360           0.683 0.072 1.000
```

## Poder do Wilcoxon pareado em MTTDiag (bootstrap de pares-piloto)
```
  n  wilcoxon_power
 30           0.435
 60           0.725
 90           0.840
120           0.965
180           0.985
240           1.000
```

> Interpretação: o piloto é pequeno; os intervalos refletem essa incerteza. Use o cenário *conservador* como N de planejamento e registre o N escolhido no ADR-0009 antes de coletar dados.