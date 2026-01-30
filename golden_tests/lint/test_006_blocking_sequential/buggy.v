module counter(
    input clk,
    input rst,
    output reg [7:0] count
);
    always @(posedge clk) begin
        if (rst)
            count = 8'b0;        // Should be <=
        else
            count = count + 1;   // Should be <=
    end
endmodule
