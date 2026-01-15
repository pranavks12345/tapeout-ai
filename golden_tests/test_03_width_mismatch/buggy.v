module register(
    input clk,
    input [7:0] data_in,
    output reg [3:0] data_out  // 4-bit output
);
    always @(posedge clk) begin
        data_out <= data_in;  // ERROR: Assigning 8-bit to 4-bit
    end
endmodule
