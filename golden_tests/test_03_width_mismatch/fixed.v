module register(
    input clk,
    input [7:0] data_in,
    output reg [7:0] data_out  // FIXED: Changed to 8-bit
);
    always @(posedge clk) begin
        data_out <= data_in;  // Now widths match
    end
endmodule
