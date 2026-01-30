module multibit_cdc(
    input clk1,
    input clk2,
    input [7:0] data_in,
    output reg [7:0] data_out
);
    reg [7:0] data_clk1;
    
    always @(posedge clk1) begin
        data_clk1 <= data_in;
    end
    
    always @(posedge clk2) begin
        data_out <= data_clk1;  // Multi-bit CDC - needs Gray code
    end
endmodule
