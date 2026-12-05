module spi_master(
    input clk,
    input rst_n,
    input start,
    input [7:0] data_in,
    output reg sclk,
    output reg mosi,
    input miso,
    output reg [7:0] data_out,
    output reg busy,
    output reg done
);
    reg [2:0] bit_cnt;
    reg [7:0] shift_reg
    reg [3:0] clk_div;
    reg running;

    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            sclk <= 0;
            mosi <= 0;
            busy <= 0;
            done <= 0;
            bit_cnt <= 0;
            shift_reg <= 0;
            clk_div <= 0;
            running <= 0;
        end else begin
            done <= 0;
            if (!running && start) begin
                shift_reg <= data_in;
                running <= 1;
                busy <= 1;
                bit_cnt <= 0;
                clk_div <= 0;
            end else if (running) begin
                clk_div <= clk_div + 1
                if (clk_div == 4'd7) begin
                    sclk <= ~sclk;
                    if (sclk) begin
                        shift_reg <= {shift_reg[6:0], miso};
                        bit_cnt <= bit_cnt + 1;
                        if (bit_cnt == 3'd7) begin
                            running <= 0;
                            busy <= 0;
                            done <= 1;
                            data_out <= {shift_reg[6:0], miso};
                        end
                    end else begin
                        mosi <= shift_reg[7];
                    end
                end
            end
        end
    end
endmodule
