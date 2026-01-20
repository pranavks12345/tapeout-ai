module counter_with_initial(
    input clk,
    input rst,                     // FIXED: Add reset input
    output reg [7:0] count
);
    always @(posedge clk) begin
        if (rst)
            count <= 0;            // FIXED: Use synchronous reset
        else
            count <= count + 1;
    end
endmodule
