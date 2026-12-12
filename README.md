# YardDispatch

YardDispatch models a real problem for a precast concrete supplier. A dispatcher has two trucks, one loading bay, and multiple sites that can only receive deliveries within specific windows. A truck breakdown or a last-minute urgent order can make part of the plan infeasible.

The demo plans a fictional UAE day shift. It uses pallet capacity and estimated travel times supplied by the dispatcher. The examples and results are synthetic.

**Example.** When a truck breaks down, YardDispatch recalculates the plan and lists the loads the remaining truck cannot carry. The dispatcher can review the exceptions, adjust an order and export the revised assignments as CSV. Optional AI intake extracts draft details from a message for the dispatcher to confirm.

## Run locally

Use Python 3.10 or newer. Double-click `Start.cmd` on Windows or run:

```text
python server.py
```

Open [YardDispatch](http://127.0.0.1:8070/). Manual entry and planning use Python's standard library. For AI intake, start Ollama with `llama3.2:3b` available. Set `YARD_DISPATCH_MODEL` to use another installed model, or `YARD_DISPATCH_PORT` to change the application port.

## Interview walkthrough

1. **Standard day.** Both trucks are available and all six orders fit. Hover over a trip to see load, arrival, and return times.
2. **Truck breakdown.** Truck A is unavailable. The planner assigns three orders to Truck B and flags three loads that exceed its capacity.
3. **Urgent request.** A seventh order arrives. Six fit after planning. The urgent delivery gets the 12:30 slot, the North Terminal delivery shifts by 30 minutes, and West Yard Extension is flagged.
4. **AI order intake.** Return to Standard day, click **Use example**, then **Extract details**. Check the prefilled site, pallet count, site window, travel time, and priority. Select **Save and replan** to add the reviewed order. The new order is identical to the urgent scenario.
5. **Manual edit.** Change a site's window or pallet count and inspect the exception list. Export the current assignments as CSV.

## How the planner works

- One loading slot and one unloading slot each take 30 minutes. Each truck makes one outbound journey and one return journey per delivery. Travel is fixed at 30, 60, or 90 minutes each way.
- The solver checks truck capacity and availability, the shared loading bay, the site's arrival window, and return before the shift ends.
- A dynamic program compares feasible plans on a 30-minute grid. It prioritizes scheduled urgent orders, then high-priority orders, then total orders, then assignments kept from the standard scenario. Earlier arrival breaks score ties. It exhaustively evaluates the allowed slots for up to eight orders.
- Ollama proposes draft fields. The server checks time strings, quantities, and other values against the message where possible. Unknown or unsupported values remain blank. A person reviews the draft before it enters the plan. The scheduling request runs independently of the model.

Run the checks with `python -m unittest -v`. They cover the demo outcomes, loading-bay conflicts, truck capacity, site windows, shift end, duplicate IDs, and unsupported AI draft values.

## Scope

One simulated shift, fixed travel estimates, two trucks, one load per order, and up to eight orders. Edits live in the browser session. The planner has no live traffic feed, no fleet or order-system integration, and no process for cancelling or moving dispatches already underway. The capacity number is a demo input in pallets.

Developed with AI assistance as a local portfolio prototype. The planner uses Python’s standard library, and optional order intake uses Ollama.
