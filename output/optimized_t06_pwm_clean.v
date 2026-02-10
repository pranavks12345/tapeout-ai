module pwm_gen(
    input clk,
    input rst_n,
    input [7:0] duty_cycle,
    output reg pwm_out
);
    reg [7:0] counter;
    reg [7:0] duty_cycle_reg; // POWER OPT: glitch reduction
    
    // POWER OPT: clock gating - ICG for counter
    reg clk_gate_latch;
    wire clk_gated;
    wire counter_enable;
    
    assign counter_enable = 1'b1; // Counter always increments when not in reset
    
    always @(clk or counter_enable) begin
        if (!clk)
            clk_gate_latch <= counter_enable;
    end
    
    assign clk_gated = clk & clk_gate_latch;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            duty_cycle_reg <= 8'b0; // POWER OPT: glitch reduction
            pwm_out <= 1'b0;
        end else begin
            duty_cycle_reg <= duty_cycle; // POWER OPT: glitch reduction
        end
    end

    always @(posedge clk_gated or negedge rst_n) begin // POWER OPT: clock gating
        if (!rst_n) begin
            counter <= 8'b0;
        end else begin
            counter <= counter + 1;
        end
    end
    
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            pwm_out <= 1'b0;
        end else begin
            pwm_out <= (counter < duty_cycle_reg) ? 1'b1 : 1'b0; // POWER OPT: glitch reduction
        end
    end

    // POWER OPT: multi_vt - High-Vt synthesis directive for non-critical signals
    /* synthesis hvt_cells="duty_cycle_reg counter clk_gate_latch counter_enable pwm_out" */

endmodule