module counter(
    input clk,
    input rst,
    output reg [7:0] count  // FIXED: Changed 'wire' to 'reg'
);
    always @(posedge clk) begin
        if (rst)
            count <= 8'b0;
        else
            count <= count + 1;
    end
endmodule
