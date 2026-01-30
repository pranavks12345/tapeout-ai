module counter(
    input clk,
    output [7:0] count  // Should be 'output reg'
);
    always @(posedge clk) begin
        count <= count + 1;
    end
endmodule
