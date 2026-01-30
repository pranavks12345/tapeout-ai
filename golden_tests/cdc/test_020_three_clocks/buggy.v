module three_domain(
    input clk1, clk2, clk3,
    input data_in,
    output reg data_out
);
    reg sig1, sig2;
    
    always @(posedge clk1) sig1 <= data_in;
    always @(posedge clk2) sig2 <= sig1;      // CDC 1->2
    always @(posedge clk3) data_out <= sig2;  // CDC 2->3
endmodule
