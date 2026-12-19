# Deliverable 3 — Week 12 Production Scheduling

This deliverable converts the frozen Week 12 production plan from Deliverable 2 into a schedule for packaging lines L1 and L2. It also compares weekly planning estimates with the detailed schedule and provides recommendations for management.

## How to run

1. Open [Entrega_3_Secuenciamiento.ipynb]([Entrega_3_Secuenciamiento.ipynb](https://github.com/angelolucero-cloud/GO-Grupo-2/blob/main/Entrega%203/Entrega_3_Secuenciamiento%20(2).ipynb)) in Google Colab.
2. Use a fresh runtime and select **Run all**. The notebook loads its inputs from a fixed GitHub revision. No manual CSV upload is required.
3. Allow about 15 minutes for the three optimization runs. The final cells check scheduled quantities, due dates, shift limits, setup times, and syrup availability by family.

## Key findings

- The verified schedule completes all 15 customer orders on time and all 8 remaining production lots.
- Packaging setup time fell from 20.7 to 11.8 hours. The detailed schedule required about 7.03 additional overtime hours on L2, raising the combined Week 12 setup and overtime cost by approximately CLP 516,633.
- Week 12 mixing required 51.926 of 55 regular hours under the conservative assumption that cleaning is required at the start of the week.
- The urgent order could fit into the packaging schedule, but accepting it without changing the base plan would require about 3,727 additional liters of CIT syrup.

## Assumptions and limitations

The planning solver runs were time-limited, so their total costs describe the best plans found in those runs. The 81,490.9 liters mentioned in the feedback were not added to opening inventory because their availability by syrup family could not be verified.
