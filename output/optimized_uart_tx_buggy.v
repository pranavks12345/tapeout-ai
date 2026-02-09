module uart_tx(
    input        clk,
    input        rst_n,
    input        tx_start,
    input  [7:0] tx_data,
    output reg   tx_out,
    output reg   tx_busy
);

    parameter CLKS_PER_BIT = 868;
    
    // POWER OPT: fsm_reencoding - Gray code encoding
    localparam IDLE  = 4'b0000;
    localparam START = 4'b0001;
    localparam DATA  = 4'b0011;
    localparam STOP  = 4'b0010;

    reg [3:0]  state;
    reg [3:0]  next_state;
    reg [15:0] clk_count;
    reg [2:0]  bit_index;
    reg [7:0]  tx_shift;
    reg        tx_done;

    // AREA OPT: cse - Common subexpression extraction for (1+clk_count)
    wire [15:0] clk_count_plus_one;
    assign clk_count_plus_one = clk_count + 1;

    // AREA OPT: constant_propagation - Simplified clock gating enable
    wire clk_count_en;    
    assign clk_count_en = (state != IDLE);

    // AREA OPT: unused_removal - Removed clk_count_en_latch and clk_count_gated
    // AREA OPT: unused_removal - Removed tx_shift_en, tx_shift_en_latch, tx_shift_gated

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            bit_index <= 0;
            tx_done <= 0;
        end else begin
            state <= next_state;
            
            case (state)
                IDLE: begin
                    // AREA OPT: constant_propagation
                    bit_index <= 0;
                    tx_done <= 0;
                end
                
                START: begin
                    // clk_count handled in shared counter block
                end
                
                DATA: begin
                    if (clk_count == CLKS_PER_BIT - 1) begin
                        if (bit_index < 7) begin
                            bit_index <= bit_index + 1;
                        end else begin
                            // AREA OPT: constant_propagation
                            bit_index <= 0;
                        end
                    end
                end
                
                STOP: begin
                    if (clk_count == CLKS_PER_BIT - 1) begin
                        // AREA OPT: constant_propagation
                        tx_done <= 1;
                    end
                end
            endcase
        end
    end

    // AREA OPT: resource_sharing - Shared adder for clk_count across all states
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            clk_count <= 0;
        end else begin
            case (state)
                IDLE: begin
                    // AREA OPT: constant_propagation
                    clk_count <= 0;
                end
                
                START, DATA, STOP: begin
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count_plus_one;
                    end else begin
                        // AREA OPT: constant_propagation
                        clk_count <= 0;
                    end
                end
            endcase
        end
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            // AREA OPT: constant_propagation
            tx_shift <= 8'b0;
        end else begin
            case (state)
                IDLE: begin
                    if (tx_start) begin
                        tx_shift <= tx_data;
                    end
                end
                
                DATA: begin
                    if (clk_count == CLKS_PER_BIT - 1 && bit_index < 7) begin
                        tx_shift <= tx_shift >> 1;
                    end
                end
            endcase
        end
    end

    always @(*) begin
        case (state)
            IDLE: begin
                if (tx_start)
                    next_state = START;
                else
                    next_state = IDLE;
            end
            START: begin
                if (clk_count == CLKS_PER_BIT - 1)
                    next_state = DATA;
                else
                    next_state = START;
            end
            DATA: begin
                if (bit_index == 7 && clk_count == CLKS_PER_BIT - 1)
                    next_state = STOP;
                else
                    next_state = DATA;
            end
            STOP: begin
                if (clk_count == CLKS_PER_BIT - 1)
                    next_state = IDLE;
                else
                    next_state = STOP;
            end
            default: next_state = IDLE;
        endcase
    end

    always @(*) begin
        case (state)
            // AREA OPT: constant_propagation
            IDLE:    tx_out = 1'b1;
            START:   tx_out = 1'b0;
            DATA:    tx_out = tx_shift[0];
            STOP:    tx_out = 1'b1;
            default: tx_out = 1'b1;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            // AREA OPT: constant_propagation
            tx_busy <= 1'b0;
        else
            tx_busy <= (state != IDLE);
    end

endmodule