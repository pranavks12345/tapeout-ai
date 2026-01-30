module spi_master(
    input clk,
    input [7:0] data_in,
    input start,
    output reg sclk, mosi,
    output done
);
    reg [2:0] bit_count;
    reg [7:0] data_reg;
    reg active;
    
    assign done = !active;
    
    always @(posedge clk) begin
        if (start) begin
            data_reg = data_in;    // Blocking
            bit_count = 0;         // Blocking
            active = 1;            // Blocking
        end
        else if (active) begin
            mosi = data_reg[7];    // Should be non-blocking
            data_reg = data_reg << 1;
            bit_count = bit_count + 1;
            if (bit_count == 8)
                active = 0;
        end
    end
endmodule
