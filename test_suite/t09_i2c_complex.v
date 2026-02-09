module i2c_master(
    input clk,
    input rst_n,
    input start,
    input [6:0] addr,
    input rw,
    input [7:0] data_wr,
    output reg [7:0] data_rd,
    output reg busy,
    output reg ack_error,
    inout sda,
    output reg scl
);
    localparam IDLE    = 4'd0;
    localparam START_B = 4'd1;
    localparam ADDR    = 4'd2;
    localparam RW_BIT  = 4'd3;
    localparam ACK1    = 4'd4;
    localparam WRITE   = 4'd5;
    localparam READ    = 4'd6;
    localparam ACK2    = 4'd7;
    localparam STOP    = 4'd8;

    reg [3:0] state, next_state;
    reg [2:0] bit_cnt;
    reg [7:0] shift_reg;
    reg sda_out, sda_oe;
    reg [7:0] clk_cnt;

    assign sda = sda_oe ? sda_out : 1'bz;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            state <= IDLE;
            scl <= 1;
            sda_out <= 1;
            sda_oe <= 0;
            busy <= 0;
            ack_error <= 0;
            bit_cnt <= 0;
            shift_reg <= 0;
            clk_cnt <= 0;
            data_rd <= 0;
        end else begin
            state <= next_state;
            case (state)
                IDLE: begin
                    if (start) begin
                        busy <= 1;
                        shift_reg <= {addr, rw};
                        ack_error <= 0;
                    end
                end
                START_B: begin
                    sda_oe <= 1;
                    sda_out <= 0;
                    clk_cnt <= clk_cnt + 1;
                end
                ADDR: begin
                    sda_oe <= 1;
                    sda_out <= shift_reg[7];
                    if (clk_cnt == 8'd10) begin
                        shift_reg <= {shift_reg[6:0], 1'b0};
                        bit_cnt <= bit_cnt + 1;
                        clk_cnt <= 0;
                    end else begin
                        clk_cnt <= clk_cnt + 1;
                    end
                end
                ACK1: begin
                    sda_oe <= 0;
                    if (clk_cnt == 8'd10) begin
                        if (sda) ack_error <= 1;
                        shift_reg <= rw ? 8'hFF : data_wr;
                        bit_cnt <= 0;
                        clk_cnt <= 0;
                    end else begin
                        clk_cnt <= clk_cnt + 1;
                    end
                end
                WRITE: begin
                    sda_oe <= 1;
                    sda_out <= shift_reg[7];
                    if (clk_cnt == 8'd10) begin
                        shift_reg <= {shift_reg[6:0], 1'b0};
                        bit_cnt <= bit_cnt + 1;
                        clk_cnt <= 0;
                    end else begin
                        clk_cnt <= clk_cnt + 1;
                    end
                end
                READ: begin
                    sda_oe <= 0;
                    if (clk_cnt == 8'd10) begin
                        data_rd <= {data_rd[6:0], sda};
                        bit_cnt <= bit_cnt + 1;
                        clk_cnt <= 0;
                    end else begin
                        clk_cnt <= clk_cnt + 1;
                    end
                end
                STOP: begin
                    sda_oe <= 1;
                    sda_out <= 1;
                    busy <= 0;
                    clk_cnt <= 0;
                    bit_cnt <= 0;
                end
            endcase
        end
    end

    always @(*) begin
        case (state)
            IDLE:    next_state = start ? START_B : IDLE;
            START_B: next_state = (clk_cnt == 8'd5) ? ADDR : START_B;
            ADDR:    next_state = (bit_cnt == 3'd7 && clk_cnt == 8'd10) ? ACK1 : ADDR;
            RW_BIT:  next_state = (clk_cnt == 8'd10) ? ACK1 : RW_BIT;
            ACK1:    begin
                if (clk_cnt == 8'd10)
                    next_state = ack_error ? STOP : (rw ? READ : WRITE);
                else
                    next_state = ACK1;
            end
            WRITE:   next_state = (bit_cnt == 3'd7 && clk_cnt == 8'd10) ? ACK2 : WRITE;
            READ:    next_state = (bit_cnt == 3'd7 && clk_cnt == 8'd10) ? ACK2 : READ;
            ACK2:    next_state = (clk_cnt == 8'd10) ? STOP : ACK2;
            STOP:    next_state = IDLE;
            default: next_state = IDLE;
        endcase
    end
endmodule
