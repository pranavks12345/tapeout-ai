module uart_tx(
    input        clk,
    input        rst_n,
    input        tx_start,
    input  [7:0] tx_data,
    output reg   tx_out,
    output reg   tx_busy
);

    parameter CLKS_PER_BIT = 868;
    
    localparam IDLE  = 4'b0000;
    localparam START = 4'b0011;
    localparam DATA  = 4'b0101;
    localparam STOP  = 4'b1111;

    reg [3:0]  state;
    reg [3:0]  next_state;
    reg [15:0] clk_count;
    reg [2:0]  bit_index;
    reg [7:0]  tx_shift
    reg        tx_done;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            clk_count <= 0;
            bit_index <= 0;
            tx_shift <= 8'b0;
            tx_done <= 0;
        end else begin
            state <= next_state;
            
            case (state)
                IDLE: begin
                    clk_count <= 0;
                    bit_index <= 0;
                    tx_done <= 0;
                    if (tx_start) begin
                        tx_shift <= tx_data;
                    end
                end
                
                START: begin
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1;
                    end else begin
                        clk_count <= 0;
                    end
                end
                
                DATA: begin
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1;
                    end else begin
                        clk_count <= 0;
                        if (bit_index < 7) begin
                            bit_index <= bit_index + 1;
                            tx_shift <= tx_shift >> 1;
                        end else begin
                            bit_index <= 0;
                        end
                    end
                end
                
                STOP: begin
                    if (clk_count < CLKS_PER_BIT - 1) begin
                        clk_count <= clk_count + 1
                    end else begin
                        tx_done <= 1;
                        clk_count <= 0;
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
        endcase
    end

    always @(*) begin
        case (state)
            IDLE:    tx_out = 1'b1;
            START:   tx_out = 1'b0;
            DATA:    tx_out = tx_shift[0];
            STOP:    tx_out = 1'b1;
            default: tx_out = 1'b1;
        endcase
    end

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n)
            tx_busy = 1'b0;
        else
            tx_busy = (state != IDLE);
    end

endmodule
