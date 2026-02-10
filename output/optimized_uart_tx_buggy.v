module uart_tx(
    input clk,
    input rst_n,
    input [7:0] data_in,
    input tx_start,
    output reg tx_out,
    output reg tx_busy,
    output reg tx_done
);
    parameter CLKS_PER_BIT = 868;
    
    // POWER OPT: fsm_reencoding - Gray code encoding
    localparam IDLE  = 2'b00;
    localparam START = 2'b01;
    localparam DATA  = 2'b11;
    localparam STOP  = 2'b10;

    reg [1:0] state;
    reg [15:0] clk_count;
    reg [2:0] bit_idx;
    reg [7:0] tx_data;
    
    // POWER OPT: glitch_reduction - Register data_in to reduce glitches
    reg [7:0] data_in_reg;
    
    // POWER OPT: clock_gating - Clock gating for clk_count
    wire clk_count_en;
    wire clk_count_gated;
    reg clk_count_en_latch;
    
    assign clk_count_en = (state == START && clk_count < CLKS_PER_BIT - 1) ||
                         (state == DATA && clk_count < CLKS_PER_BIT - 1) ||
                         (state == STOP && clk_count < CLKS_PER_BIT - 1) ||
                         (state == IDLE && tx_start) ||
                         (state == START && clk_count == CLKS_PER_BIT - 1) ||
                         (state == DATA && clk_count == CLKS_PER_BIT - 1);
    
    always @(clk or clk_count_en) begin
        if (!clk)
            clk_count_en_latch <= clk_count_en;
    end
    
    assign clk_count_gated = clk & clk_count_en_latch;
    
    // POWER OPT: clock_gating - Clock gating for tx_data
    wire tx_data_en;
    wire tx_data_gated;
    reg tx_data_en_latch;
    
    assign tx_data_en = (state == IDLE && tx_start);
    
    always @(clk or tx_data_en) begin
        if (!clk)
            tx_data_en_latch <= tx_data_en;
    end
    
    assign tx_data_gated = clk & tx_data_en_latch;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            bit_idx <= 0;
            tx_busy <= 1'b0;
            tx_done <= 1'b0;
            tx_out <= 1'b1;
            data_in_reg <= 8'b0;
        end else begin
            // POWER OPT: glitch_reduction
            data_in_reg <= data_in;
            
            case (state)
                IDLE: begin
                    tx_done <= 1'b0;
                    tx_out <= 1'b1;
                    if (tx_start) begin
                        tx_busy <= 1'b1;
                        state <= START;
                    end
                end
                START: begin
                    tx_out <= 1'b0;
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        // Clock gated increment handled in separate block
                    end else begin
                        bit_idx <= 0;
                        state <= DATA;
                    end
                end
                DATA: begin
                    tx_out <= tx_data[bit_idx];
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        // Clock gated increment handled in separate block
                    end else begin
                        if (bit_idx < 7) begin
                            bit_idx <= bit_idx + 1;
                        end else begin
                            state <= STOP;
                        end
                    end
                end
                STOP: begin
                    tx_out <= 1'b1;
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        // Clock gated increment handled in separate block
                    end else begin
                        tx_done <= 1'b1;
                        tx_busy <= 1'b0;
                        state <= IDLE;
                    end
                end
                default: begin
                    state <= IDLE;
                end
            endcase
        end
    end
    
    // POWER OPT: clock_gating - Separate always block for gated clk_count
    always @(posedge clk_count_gated or negedge rst_n) begin
        if (!rst_n) begin
            clk_count <= 0;
        end else begin
            if ((state == START || state == DATA || state == STOP) && clk_count < CLKS_PER_BIT - 1) begin
                clk_count <= clk_count + 1;
            end else begin
                clk_count <= 0;
            end
        end
    end
    
    // POWER OPT: clock_gating - Separate always block for gated tx_data
    always @(posedge tx_data_gated or negedge rst_n) begin
        if (!rst_n) begin
            tx_data <= 8'b0;
        end else begin
            tx_data <= data_in_reg;
        end
    end

endmodule