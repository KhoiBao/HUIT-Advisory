============================================================
EVALUATION SUMMARY
============================================================
Retrieval Precision@8: 33/50 = 66.00% => need more test, due to 429 exhaust
Generation BERT F1:    0.676
Avg Latency:           10.51s
Combined (avg):        66.82%

By Stratum (Retrieval):
  course_syllabi: 10/13 = 76.92% (avg match: 0.723)
  degree_credits: 8/12 = 66.67% (avg match: 0.746)
  general_admin: 11/18 = 61.11% (avg match: 0.491)
  learning_outcome: 4/7 = 57.14% (avg match: 0.667)

By Stratum (Generation):
  course_syllabi: BERT F1=0.712, Latency=2.70s
  degree_credits: BERT F1=0.685, Latency=12.99s
  general_admin: BERT F1=0.634, Latency=17.52s
  learning_outcome: BERT F1=0.705, Latency=2.70s
